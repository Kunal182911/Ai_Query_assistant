"""
Loader integration test: confirm load_dataset calls cleaning correctly
and schema_snapshot is saved.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from data_engine.loader import load_dataset, build_schema_snapshot


def test_loader_cleaning_and_schema():
    # Create a small sample CSV
    path = 'sample_loader.csv'
    with open(path, 'w') as f:
        f.write('date,sales\n2024-01-01,100\n2024-01-02,200\n')

    summary = load_dataset(path, table_name='dataset_loader_test')

    assert summary['final_rows'] == 2
    assert summary['final_cols'] == 2
    assert 'schema_snapshot' in summary
    assert summary['schema_snapshot']['row_count'] == 2
    assert summary['schema_snapshot']['column_count'] == 2
    assert 'date' in summary['schema_snapshot']['columns']
    assert 'sales' in summary['schema_snapshot']['columns']

    os.remove(path)
    print('Loader integration test passed.')


if __name__ == '__main__':
    test_loader_cleaning_and_schema()