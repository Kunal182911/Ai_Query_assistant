"""
Management command: load_dataset

Usage:
  python manage.py load_dataset --file <path> [--table <table_name>]

Reads the file through the cleaner pipeline, loads it into PostgreSQL
via SQLAlchemy to_sql(), and saves a Dataset model row.
"""
import os
import argparse
import logging
from django.core.management.base import BaseCommand

from data_engine.loader import load_dataset, save_dataset_to_model

logger = logging.getLogger('data_engine')


class Command(BaseCommand):
    help = "Load a dataset file into PostgreSQL via the cleaner pipeline."

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='Path to the CSV/Excel file')
        parser.add_argument('--table', required=False, help='Target PostgreSQL table name')

    def handle(self, *args, **options):
        file_path = options['file']
        table_name = options.get('table')

        if not os.path.exists(file_path):
            self.stdout.write(self.style.ERROR(f"File not found: {file_path}"))
            return

        self.stdout.write(self.style.SUCCESS(f"Loading dataset from: {file_path}"))

        try:
            summary = load_dataset(file_path, table_name=table_name)
            dataset = save_dataset_to_model(summary)

            self.stdout.write(self.style.SUCCESS(
                f"\nDataset saved to model:\n"
                f"  id={dataset.id}\n"
                f"  table={dataset.table_name}\n"
                f"  rows={summary['final_rows']}\n"
                f"  cols={summary['final_cols']}\n"
            ))
        except Exception as e:
            logger.error(f"load_dataset failed: {e}")
            self.stdout.write(self.style.ERROR(f"Failed: {e}"))
            raise SystemExit(1)