"""
Data cleaning utilities for the data_engine app.

Each cleaning step logs its input/output/errors/counts.
"""
import logging
import pandas as pd
import numpy as np
import io
import chardet
from datetime import datetime

logger = logging.getLogger('data_engine')


def detect_encoding(file_bytes: bytes) -> str:
    """Detect file encoding using chardet."""
    result = chardet.detect(file_bytes)
    encoding = result.get('encoding', 'utf-8')
    logger.info(f"Detected encoding: {encoding} (confidence: {result.get('confidence', 0):.2f})")
    return encoding


def load_dataframe(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """
    Load a CSV or Excel file into a pandas DataFrame.
    Logs input file info and output row/column counts.
    """
    logger.info(f"Loading file: {filename} ({len(file_bytes)} bytes)")
    try:
        if filename.lower().endswith(('.xls', '.xlsx')):
            df = pd.read_excel(io.BytesIO(file_bytes), engine='openpyxl')
            logger.info(f"Loaded Excel file -> {df.shape[0]} rows, {df.shape[1]} columns")
        else:
            encoding = detect_encoding(file_bytes)
            df = pd.read_csv(io.BytesIO(file_bytes), encoding=encoding, low_memory=False)
            logger.info(f"Loaded CSV file (encoding={encoding}) -> {df.shape[0]} rows, {df.shape[1]} columns")
        return df
    except Exception as e:
        logger.error(f"Failed to load dataframe: {e}")
        raise


def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names: lowercase, strip, replace spaces with underscores."""
    before = list(df.columns)
    df.columns = (
        df.columns
        .str.strip()
        .str.lower()
        .str.replace(r'\s+', '_', regex=True)
        .str.replace(r'[^a-z0-9_]', '', regex=True)
    )
    after = list(df.columns)
    logger.info(f"Column name cleaning: {len(before)} columns processed.")
    return df


def drop_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Remove duplicate rows."""
    before = len(df)
    df = df.drop_duplicates()
    after = len(df)
    removed = before - after
    logger.info(f"Duplicate removal: {removed} rows removed ({after} remaining).")
    return df


def handle_missing_values(df: pd.DataFrame, strategy: str = 'auto') -> pd.DataFrame:
    """
    Handle missing values.
    - 'auto': drop columns with >50% missing, fill numeric with median, fill categorical with mode.
    - 'drop': drop any row with any missing value.
    - 'fill': fill numeric with mean, categorical with mode.
    """
    before_rows = len(df)
    before_cols = len(df.columns)

    if strategy == 'drop':
        df = df.dropna()
        logger.info(f"Missing value handling (drop): {before_rows - len(df)} rows dropped.")
    elif strategy == 'fill':
        for col in df.columns:
            if df[col].dtype in ['int64', 'float64']:
                df[col] = df[col].fillna(df[col].mean())
            else:
                df[col] = df[col].fillna(df[col].mode().iloc[0] if not df[col].mode().empty else '')
        logger.info(f"Missing value handling (fill): filled all columns.")
    else:  # auto
        # Drop columns with >50% missing
        threshold = len(df) * 0.5
        cols_before = len(df.columns)
        df = df.dropna(thresh=threshold, axis=1)
        cols_dropped = cols_before - len(df.columns)
        # Fill remaining
        for col in df.columns:
            if df[col].dtype in ['int64', 'float64']:
                df[col] = df[col].fillna(df[col].median())
            else:
                df[col] = df[col].fillna(df[col].mode().iloc[0] if not df[col].mode().empty else '')
        logger.info(f"Missing value handling (auto): {cols_dropped} columns dropped, remaining filled.")

    logger.info(f"Missing value handling complete: {len(df)} rows, {len(df.columns)} columns.")
    return df


def infer_data_types(df: pd.DataFrame) -> pd.DataFrame:
    """Try to convert date-like columns and numeric columns."""
    for col in df.columns:
        # Try datetime
        try:
            converted = pd.to_datetime(df[col], infer_datetime_format=True, errors='raise')
            df[col] = converted
            logger.info(f"Column '{col}' converted to datetime.")
            continue
        except (ValueError, TypeError):
            pass
        # Try numeric
        try:
            if df[col].dtype == 'object':
                converted = pd.to_numeric(df[col].str.replace(',', '').str.replace('$', '').str.strip(), errors='raise')
                df[col] = converted
                logger.info(f"Column '{col}' converted to numeric.")
        except (ValueError, TypeError, AttributeError):
            pass
    logger.info(f"Data type inference complete for {len(df.columns)} columns.")
    return df


def run_full_pipeline(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """
    Run the full cleaning pipeline on a file.
    Logs every step with counts.
    """
    logger.info(f"=== Starting full cleaning pipeline for: {filename} ===")
    df = load_dataframe(file_bytes, filename)
    df = clean_column_names(df)
    df = drop_duplicates(df)
    df = handle_missing_values(df, strategy='auto')
    df = infer_data_types(df)
    logger.info(f"=== Cleaning pipeline complete: {df.shape[0]} rows, {df.shape[1]} columns ===")
    return df