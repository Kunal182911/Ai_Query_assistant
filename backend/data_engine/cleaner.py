"""
Universal data cleaning engine.

Works on any uploaded tabular file. Each function is independently testable.
Logs every step with input/output shapes and counts.
"""
import re
import io
import html
import logging
import chardet
import pandas as pd
import numpy as np
from dateutil import parser as dateutil_parser
from django.conf import settings

logger = logging.getLogger('data_engine')

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


class UnsupportedFileError(Exception):
    """Raised when a file cannot be read by any supported reader."""
    pass


# ---------------------------------------------------------------------------
# 1.  detect_and_read_file
# ---------------------------------------------------------------------------

def detect_and_read_file(file_path: str) -> pd.DataFrame:
    """
    Detect encoding via chardet, strip BOM, and read CSV/Excel/tab-delimited.

    Cap file size at 20 MB; reject larger uploads before reading.
    Tries: pd.read_csv -> pd.read_csv(sep='\\t') -> pd.read_excel.
    Raises UnsupportedFileError if all attempts fail.
    """
    logger.info(f"Reading file: {file_path}")

    # --- file size check ---
    import os
    fsize = os.path.getsize(file_path)
    if fsize > MAX_FILE_SIZE_BYTES:
        msg = f"File size {fsize / 1024 / 1024:.1f} MB exceeds limit of 20 MB."
        logger.error(msg)
        raise UnsupportedFileError(msg)

    # --- read raw bytes and detect encoding ---
    with open(file_path, 'rb') as f:
        raw = f.read()

    enc_result = chardet.detect(raw[:100000])  # sample first ~100KB
    encoding = enc_result.get('encoding', 'utf-8') or 'utf-8'
    confidence = enc_result.get('confidence', 0)
    logger.info(f"Detected encoding: {encoding} (confidence: {confidence:.2f})")

    # --- strip BOM if present ---
    text = raw.decode(encoding, errors='replace')
    text = re.sub(r'^\ufeff', '', text)
    cleaned_bytes = text.encode(encoding)

    # --- try readers ---
    attempts = [
        ('pd.read_csv (,)', lambda: pd.read_csv(io.BytesIO(cleaned_bytes), encoding=encoding, low_memory=False)),
        ('pd.read_csv (tab)', lambda: pd.read_csv(io.BytesIO(cleaned_bytes), sep='\t', encoding=encoding, low_memory=False)),
        ('pd.read_excel', lambda: pd.read_excel(file_path)),
    ]

    last_exc = None
    for label, reader in attempts:
        try:
            df = reader()
            logger.info(f"Reader '{label}' succeeded: {df.shape[0]} rows x {df.shape[1]} cols")
            return df
        except Exception as e:
            logger.debug(f"Reader '{label}' failed: {e}")
            last_exc = e

    raise UnsupportedFileError(
        f"Could not read file as CSV, TSV, or Excel. Last error: {last_exc}"
    )


# ---------------------------------------------------------------------------
# 2.  normalize_column_names
# ---------------------------------------------------------------------------

def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """
    Regex pipeline per column name:
      1. Remove BOM (^\\ufeff)
      2. Strip leading/trailing whitespace
      3. Replace spaces, hyphens, dots with underscore
      4. Remove remaining non-word characters
      5. Lowercase
      6. Collapse multiple underscores
      7. Strip trailing/leading underscores
    Auto-suffix duplicates with _2, _3, etc.
    """
    logger.info(f"Normalizing {len(df.columns)} column names...")

    new_names = []
    for name in df.columns:
        col = str(name)
        col = re.sub(r'^\ufeff', '', col)
        col = col.strip()
        col = re.sub(r'[\s\-\.]+', '_', col)
        col = re.sub(r'[^\w]', '', col)
        col = col.lower()
        col = re.sub(r'_+', '_', col)
        col = col.strip('_')
        new_names.append(col)

    # Deduplicate
    seen = {}
    deduped = []
    for col in new_names:
        if col in seen:
            seen[col] += 1
            deduped.append(f"{col}_{seen[col]}")
        else:
            seen[col] = 0
            deduped.append(col)

    df.columns = deduped
    logger.info(f"Column names normalized. Final columns: {list(df.columns)}")
    return df


# ---------------------------------------------------------------------------
# 3.  clean_text_columns
# ---------------------------------------------------------------------------

def clean_text_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    For every object/string column:
      - HTML-unescape entities
      - Strip HTML tags
      - Normalize unicode whitespace
    If unique-value ratio < 5 %, treat as categorical and apply .str.title().
    """
    logger.info("Cleaning text columns...")

    for col in df.select_dtypes(include=['object']).columns:
        # Apply per-value transformations
        cleaned = df[col].astype(str).apply(_clean_text_value)
        df[col] = cleaned

        # Detect categorical vs free-text
        ratio = df[col].nunique() / max(len(df), 1)
        if ratio < 0.05:
            df[col] = df[col].str.title()
            logger.debug(f"  '{col}' treated as categorical (unique ratio={ratio:.3f}) - title-cased")
        else:
            logger.debug(f"  '{col}' treated as free-text (unique ratio={ratio:.3f}) - leaving casing")

    return df


def _clean_text_value(val: str) -> str:
    """Apply all text transformations to a single value."""
    if pd.isna(val):
        return val
    val = html.unescape(str(val))
    val = re.sub(r'<[^>]+>', '', val)           # strip HTML tags
    val = re.sub(r'[\s\u00a0\u200b]+', ' ', val).strip()  # normalize whitespace
    return val


# ---------------------------------------------------------------------------
# 4.  clean_numeric_columns
# ---------------------------------------------------------------------------

def clean_numeric_columns(df: pd.DataFrame) -> tuple:
    """
    For columns where >50 % of non-null sample values match numeric/currency
    patterns, apply per-value regex cleaning then pd.to_numeric(errors='coerce').
    Validate cleaned values against r'^-?\\d+\\.?\\d*$'; non-matches become NaN.
    Returns df and a dict of {col: failure_count}.
    """
    logger.info("Cleaning numeric columns...")
    failures = {}

    for col in df.columns:
        # Skip non-object columns
        if df[col].dtype not in ('object', 'string'):
            continue

        non_null = df[col].dropna()
        if len(non_null) == 0:
            continue

        # Sample up to 2000 values for the pattern check
        sample = non_null.head(2000).astype(str)

        # Count how many match numeric/currency patterns
        numeric_pattern = re.compile(
            r'^\(?[\d,]+\.?\d*\)?$'       # 123, 1,234.56, (1,234.56)
            r'|^[\d\.]+\s*%$'              # 12.5%
            r'|^[\+\-]?[\d,]+\.?\d*$'      # -123, +456.78
        )
        matches = sample.apply(lambda v: bool(numeric_pattern.match(v.strip())))
        match_ratio = matches.sum() / len(sample)

        if match_ratio > 0.50:
            logger.info(f"  '{col}': {match_ratio:.0%} values match numeric pattern - converting")
            # Apply per-value regex cleaning
            cleaned_series = non_null.astype(str).apply(_clean_numeric_value)
            # Use pd.to_numeric on the cleaned values
            converted = pd.to_numeric(cleaned_series, errors='coerce')

            # Validate
            valid_pattern = re.compile(r'^-?\d+\.?\d*$')
            valid_mask = converted.astype(str).apply(lambda v: bool(valid_pattern.match(v)))
            fail_count = (~valid_mask).sum()
            if fail_count > 0:
                failures[col] = int(fail_count)
                logger.debug(f"    {fail_count} values failed validation - NaN")

            # Write back
            df[col] = converted

    logger.info(f"Numeric cleaning complete. Failures: {failures}")
    return df, failures


def _clean_numeric_value(val: str) -> str:
    """Clean a single numeric-like value."""
    val = val.strip()
    # Parentheses become negative
    val = re.sub(r'\(([\d,\.]+)\)', r'-\1', val)
    # Percentage to decimal
    m = re.match(r'^([\d\.]+)\s*%$', val)
    if m:
        try:
            return str(float(m.group(1)) / 100.0)
        except ValueError:
            pass
    # Strip all non-digit, non-dot, non-minus characters
    val = re.sub(r'[^\d\.\-]', '', val)
    return val


# ---------------------------------------------------------------------------
# 5.  clean_date_columns
# ---------------------------------------------------------------------------

def clean_date_columns(df: pd.DataFrame) -> tuple:
    """
    Identify likely date columns by header pattern or value sample parsing.
    Pass 1: pd.to_datetime(errors='coerce')
    Also handle Excel serial numbers (int in 25000-60000 range).
    Pass 2 fallback: dateutil.parser.parse per value.
    Log how many values remain unparsed after both passes.
    """
    logger.info("Cleaning date columns...")
    date_header_pattern = re.compile(r'(?i)date|dt|time')
    unparsed_counts = {}

    for col in df.columns:
        # Skip numeric columns
        if df[col].dtype in ('int64', 'float64'):
            # Check for Excel serial numbers in date-flagged columns
            if date_header_pattern.search(col) and df[col].dtype in ('int64', 'float64'):
                in_range = df[col].dropna().between(25000, 60000)
                if in_range.sum() > len(df[col].dropna()) * 0.5:
                    logger.info(f"  '{col}': detected Excel serial numbers - converting")
                    df[col] = pd.to_datetime(df[col], origin='1899-12-30', unit='D', errors='coerce')
                continue
            else:
                continue

        if df[col].dtype not in ('object', 'string'):
            continue

        non_null = df[col].dropna()
        if len(non_null) == 0:
            continue

        sample = non_null.head(100).astype(str)

        # Check if header suggests date
        header_hint = bool(date_header_pattern.search(col))

        # Check if sample values parse as dates
        parse_success = 0
        for v in sample:
            try:
                pd.to_datetime(v)
                parse_success += 1
            except (ValueError, TypeError):
                pass
        sample_ratio = parse_success / len(sample)

        if not header_hint and sample_ratio < 0.5:
            continue  # not a date column

        logger.info(f"  '{col}': header_hint={header_hint}, sample_parse_ratio={sample_ratio:.0%}")

        # Pass 1: pd.to_datetime
        before = df[col].isna().sum()
        converted = pd.to_datetime(df[col], errors='coerce')
        after_pass1 = converted.isna().sum()
        logger.debug(f"    Pass 1: {after_pass1 - before} new NaT")

        # Pass 2: fallback per-value with dateutil
        if after_pass1 > before:
            mask = converted.isna() & df[col].notna()
            for idx in mask[mask].index:
                try:
                    parsed = dateutil_parser.parse(str(df[col].iloc[idx]), fuzzy=True)
                    converted.iloc[idx] = parsed
                except (ValueError, TypeError, AttributeError):
                    pass

        after_pass2 = converted.isna().sum()
        unparsed = after_pass2 - before
        if unparsed > 0:
            unparsed_counts[col] = int(unparsed)
            logger.debug(f"    Pass 2: {unparsed} values still unparsed")

        df[col] = converted
        logger.info(f"    Final: {df[col].notna().sum()} parsed dates")

    logger.info(f"Date cleaning complete. Unparsed counts: {unparsed_counts}")
    return df, unparsed_counts


# ---------------------------------------------------------------------------
# 6.  remove_junk_rows_and_columns
# ---------------------------------------------------------------------------

def remove_junk_rows_and_columns(df: pd.DataFrame) -> tuple:
    """
    - Drop columns/rows that are 100 % null.
    - Scan last 5 rows: if majority-NaN + text matching
      (?i)total|subtotal|grand total|summary -> drop that row.
    - Drop exact duplicate rows.
    Returns df and a report dict with counts.
    """
    logger.info("Removing junk rows and columns...")
    report = {}

    # --- fully null columns ---
    before_cols = len(df.columns)
    null_cols = df.columns[df.isnull().all()].tolist()
    df = df.dropna(axis=1, how='all')
    after_cols = len(df.columns)
    report['columns_dropped_empty'] = null_cols
    if null_cols:
        logger.info(f"  Dropped {len(null_cols)} fully-null columns: {null_cols}")

    # --- fully null rows ---
    before_rows = len(df)
    df = df.dropna(axis=0, how='all')
    after_rows = len(df)
    rows_dropped_null = before_rows - after_rows
    logger.info(f"  Dropped {rows_dropped_null} fully-null rows")

    # --- footer row scan (last 5) ---
    footer_pattern = re.compile(r'(?i)total|subtotal|grand\s*total|summary')
    rows_dropped_footer = 0
    for i in range(min(5, len(df))):
        row_idx = len(df) - 1 - i
        if row_idx < 0:
            break
        row = df.iloc[row_idx]
        null_count = row.isna().sum()
        # If majority NaN or contains footer text
        is_footer = (null_count > len(row) * 0.5)
        if not is_footer:
            row_text = ' '.join(row.astype(str).values)
            is_footer = bool(footer_pattern.search(row_text))
        if is_footer:
            df = df.drop(df.index[row_idx])
            rows_dropped_footer += 1
            logger.debug(f"  Dropped footer row at index {row_idx}")

    report['rows_dropped_footer'] = rows_dropped_footer
    if rows_dropped_footer:
        logger.info(f"  Dropped {rows_dropped_footer} footer rows")

    # --- exact duplicate rows ---
    before_dedup = len(df)
    df = df.drop_duplicates()
    rows_dropped_duplicate = before_dedup - len(df)
    report['rows_dropped_duplicate'] = rows_dropped_duplicate
    if rows_dropped_duplicate:
        logger.info(f"  Dropped {rows_dropped_duplicate} duplicate rows")

    logger.info(f"Junk removal complete: {len(df)} rows x {len(df.columns)} cols")
    return df, report


# ---------------------------------------------------------------------------
# 7.  clean_dataframe  (orchestrator)
# ---------------------------------------------------------------------------

def clean_dataframe(df: pd.DataFrame) -> tuple:
    """
    Orchestrates the full cleaning pipeline and returns (cleaned_df, report).

    Pipeline order:
      1. normalize_column_names
      2. remove_junk_rows_and_columns
      3. clean_text_columns
      4. clean_numeric_columns
      5. clean_date_columns

    Returns:
        (pd.DataFrame, dict)
    """
    logger.info("=" * 60)
    logger.info("Starting full data cleaning pipeline")
    logger.info(f"Input shape: {df.shape}")

    original_rows = len(df)
    original_cols = len(df.columns)

    df = normalize_column_names(df)

    df, junk_report = remove_junk_rows_and_columns(df)

    df = clean_text_columns(df)

    df, numeric_failures = clean_numeric_columns(df)

    df, date_unparsed = clean_date_columns(df)

    report = {
        'original_rows': original_rows,
        'final_rows': len(df),
        'original_columns': original_cols,
        'final_columns': len(df.columns),
        **junk_report,
        'numeric_coercion_failures': numeric_failures,
        'dates_unparsed_count': sum(date_unparsed.values()) if date_unparsed else 0,
        'dates_unparsed_details': date_unparsed,
    }

    logger.info(f"Cleaning complete. Final shape: {df.shape}")
    logger.info(f"Report: {report}")
    logger.info("=" * 60)

    return df, report