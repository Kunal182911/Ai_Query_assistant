"""
Chart selector manual test: exercise all major branches on sample DataFrames.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import pandas as pd
from ai_engine.chart_selector import select_chart, detect_column_types, generate_chart_image


def test_branches():
    df = pd.DataFrame({
        'date': pd.to_datetime(['2024-01-01', '2024-01-02', '2024-01-03']),
        'sales': [100, 200, 150],
        'region': ['North', 'South', 'North'],
        'product': ['A', 'B', 'A'],
    })

    # 1. date + numeric -> line
    spec = select_chart(df[['date', 'sales']], 'sales over time')
    assert spec['chart_type'] == 'line', spec

    # 2. categorical + numeric + top intent -> top-15 horizontal bar
    spec = select_chart(df[['region', 'sales']], 'top regions by sales')
    assert spec['chart_type'] == 'bar'
    assert spec.get('orientation') == 'horizontal'

    # 3. categorical + numeric default -> vertical bar
    spec = select_chart(df[['region', 'sales']], 'sales by region')
    assert spec['chart_type'] == 'bar'
    assert spec.get('orientation', 'v') == 'v'

    # 4. numeric only -> histogram
    spec = select_chart(df[['sales']], 'distribution of sales')
    assert spec['chart_type'] == 'histogram'

    # 5. single row -> stat card
    spec = select_chart(df.iloc[[0]][['sales']], 'single value')
    assert spec['chart_type'] == 'stat'

    print('Chart selector branches passed.')


if __name__ == '__main__':
    test_branches()