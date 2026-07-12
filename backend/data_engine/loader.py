"""
Dataset loader.

Reads a file, cleans it, and loads it into PostgreSQL via SQLAlchemy.
Also builds a schema snapshot for the Dataset model.
"""
import os
import logging
import pandas as pd
from sqlalchemy import create_engine
from django.conf import settings
from django.utils import timezone

from .cleaner import detect_and_read_file, clean_dataframe, UnsupportedFileError

logger = logging.getLogger('data_engine')


def build_schema_snapshot(df: pd.DataFrame, max_samples: int = 5) -> dict:
    """
    Build a schema snapshot dict from the cleaned DataFrame.

    Returns:
        {
            "columns": [...],
            "dtypes": {...},
            "samples": {...},
            "row_count": ...,
            "column_count": ...
        }
    """
    schema = {
        'columns': list(df.columns),
        'dtypes': {col: str(df[col].dtype) for col in df.columns},
        'samples': {},
        'row_count': len(df),
        'column_count': len(df.columns),
    }

    for col in df.columns:
        sample_values = df[col].head(max_samples).tolist()
        cleaned_samples = []
        for val in sample_values:
            if pd.isna(val):
                cleaned_samples.append(None)
            elif hasattr(val, 'isoformat'):
                cleaned_samples.append(val.isoformat())
            else:
                cleaned_samples.append(val)
        schema['samples'][col] = cleaned_samples

    return schema


def load_dataset(file_path: str, table_name: str = None) -> dict:
    """
    Full pipeline: detect_and_read_file -> clean_dataframe -> load into PostgreSQL.

    Args:
        file_path: Path to the uploaded file.
        table_name: Optional table name. Defaults to 'dataset_{timestamp}'.

    Returns:
        dict with Dataset metadata, schema_snapshot, cleaning_report, and summary.
    """
    logger.info(f"Starting dataset load pipeline for: {file_path}")

    # Step 1: Read file
    try:
        df = detect_and_read_file(file_path)
    except UnsupportedFileError as e:
        logger.error(f"Unsupported file: {e}")
        raise
    except Exception as e:
        logger.error(f"Failed to read file: {e}")
        raise

    original_rows = len(df)
    original_cols = len(df.columns)
    logger.info(f"File read: {original_rows} rows x {original_cols} cols")

    # Step 2: Clean dataframe
    df, cleaning_report = clean_dataframe(df)
    final_rows = len(df)
    final_cols = len(df.columns)
    logger.info(f"Cleaning complete: {final_rows} rows x {final_cols} cols")

    # Step 3: Build schema snapshot
    schema_snapshot = build_schema_snapshot(df)
    logger.info(f"Schema snapshot built: {schema_snapshot['column_count']} columns")

    # Step 4: Load into PostgreSQL via SQLAlchemy
    from django.conf import settings
    database_url = settings.DATABASE_URL

    if not table_name:
        from datetime import datetime
        table_name = f"dataset_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    try:
        engine = create_engine(database_url)
        with engine.connect() as conn:
            df.to_sql(
                name=table_name,
                con=conn,
                if_exists='replace',
                index=False,
                chunksize=1000,
                method='multi',
            )
        logger.info(f"Data loaded into PostgreSQL table '{table_name}'")
    except Exception as e:
        logger.error(f"Failed to load data into PostgreSQL: {e}")
        raise

    summary = {
        'file_path': file_path,
        'table_name': table_name,
        'original_rows': original_rows,
        'original_cols': original_cols,
        'final_rows': final_rows,
        'final_cols': final_cols,
        'rows_dropped': original_rows - final_rows,
        'columns_dropped': original_cols - final_cols,
        'cleaning_report': cleaning_report,
        'schema_snapshot': schema_snapshot,
    }

    logger.info("=" * 60)
    logger.info("DATASET LOAD SUMMARY")
    logger.info(f"  File: {file_path}")
    logger.info(f"  Table: {table_name}")
    logger.info(f"  Rows: {original_rows} -> {final_rows} (dropped {original_rows - final_rows})")
    logger.info(f"  Columns: {original_cols} -> {final_cols} (dropped {original_cols - final_cols})")
    logger.info(f"  Columns dropped (empty): {cleaning_report.get('columns_dropped_empty', [])}")
    logger.info(f"  Rows dropped (footer): {cleaning_report.get('rows_dropped_footer', 0)}")
    logger.info(f"  Rows dropped (duplicate): {cleaning_report.get('rows_dropped_duplicate', 0)}")
    logger.info(f"  Numeric failures: {cleaning_report.get('numeric_coercion_failures', {})}")
    logger.info(f"  Dates unparsed: {cleaning_report.get('dates_unparsed_count', 0)}")
    logger.info("=" * 60)

    print(f"\n{'='*60}")
    print(f"DATASET LOAD SUMMARY")
    print(f"  File: {file_path}")
    print(f"  Table: {table_name}")
    print(f"  Rows: {original_rows} -> {final_rows} (dropped {original_rows - final_rows})")
    print(f"  Columns: {original_cols} -> {final_cols} (dropped {original_cols - final_cols})")
    print(f"  Columns dropped (empty): {cleaning_report.get('columns_dropped_empty', [])}")
    print(f"  Rows dropped (footer): {cleaning_report.get('rows_dropped_footer', 0)}")
    print(f"  Rows dropped (duplicate): {cleaning_report.get('rows_dropped_duplicate', 0)}")
    print(f"  Numeric failures: {cleaning_report.get('numeric_coercion_failures', {})}")
    print(f"  Dates unparsed: {cleaning_report.get('dates_unparsed_count', 0)}")
    print(f"{'='*60}\n")

    return summary


def save_dataset_to_model(summary: dict) -> 'Dataset':
    """
    Create and save a Dataset model row using the load summary.
    """
    from core.models import Dataset

    dataset = Dataset.objects.create(
        name=os.path.basename(summary['file_path']),
        uploaded_file=summary['file_path'],
        table_name=summary['table_name'],
        schema_snapshot=summary['schema_snapshot'],
        cleaning_report=summary['cleaning_report'],
    )

    logger.info(f"Dataset model row created: id={dataset.id}, table={summary['table_name']}")
    return dataset