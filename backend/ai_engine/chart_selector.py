"""
Chart selection logic for auto-generating Plotly charts from query results.

Reuses categorical/numeric/date detection logic from the cleaner.
Decision rules:
  - len(df) <= 1 -> stat card (text)
  - date + numeric -> line
  - categorical + numeric + top/max language -> sorted top-15 horizontal bar
  - proportion language + non-negative -> pie, else bar
  - drop NaN before plotting
  - fig.write_image(path, format="png", scale=2, width=900, height=550)
  - save to media/charts/{uuid4}.png
"""
import re
import os
import uuid
import logging
import pandas as pd
import numpy as np

from django.conf import settings

logger = logging.getLogger('ai_engine')

# Ensure media/charts directory exists
CHARTS_DIR = os.path.join(settings.MEDIA_ROOT or os.path.join(settings.BASE_DIR, 'media'), 'charts')
os.makedirs(CHARTS_DIR, exist_ok=True)


def _is_date_column(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if series.dtype == 'object':
        sample = series.dropna().head(20).astype(str)
        if sample.empty:
            return False
        success = 0
        for v in sample:
            try:
                pd.to_datetime(v)
                success += 1
            except (ValueError, TypeError):
                pass
        return success / len(sample) > 0.5
    return False


def _is_categorical(series: pd.Series) -> bool:
    return series.dtype == 'object' or str(series.dtype).startswith('category')


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series)


def detect_column_types(df: pd.DataFrame) -> dict:
    """Return dict of column -> type ('date', 'numeric', 'categorical', 'other')."""
    types = {}
    for col in df.columns:
        if _is_date_column(df[col]):
            types[col] = 'date'
        elif _is_numeric(df[col]):
            types[col] = 'numeric'
        elif _is_categorical(df[col]):
            types[col] = 'categorical'
        else:
            types[col] = 'other'
    return types


def _detect_intent(question: str) -> str:
    q = (question or '').lower()
    top_words = ['top', 'highest', 'max', 'largest', 'best', 'most', 'bottom', 'lowest', 'smallest']
    proportion_words = ['proportion', 'percentage', 'share', 'distribution', 'pct', 'percent']
    if any(w in q for w in top_words):
        return 'top'
    if any(w in q for w in proportion_words):
        return 'proportion'
    return 'default'


def select_chart(df: pd.DataFrame, question: str = '') -> dict:
    """
    Return a chart spec dict:
    {
        'chart_type': 'line'|'bar'|'pie'|'scatter'|'histogram'|'stat',
        'x_col': str,
        'y_col': str|None,
        'title': str,
        'dataframe': pd.DataFrame,
        'reason': str
    }
    """
    df = df.dropna(how='all').copy()
    col_types = detect_column_types(df)

    date_cols = [c for c, t in col_types.items() if t == 'date']
    num_cols = [c for c, t in col_types.items() if t == 'numeric']
    cat_cols = [c for c, t in col_types.items() if t == 'categorical']

    intent = _detect_intent(question)

    # Stat card: too few rows
    if len(df) <= 1:
        return {
            'chart_type': 'stat',
            'x_col': None,
            'y_col': None,
            'title': question or 'Stat Card',
            'dataframe': df,
            'reason': 'single_or_no_row',
        }

    # Date + numeric -> line
    if date_cols and num_cols:
        return {
            'chart_type': 'line',
            'x_col': date_cols[0],
            'y_col': num_cols[0],
            'title': question or f'{num_cols[0]} over {date_cols[0]}',
            'dataframe': df,
            'reason': 'date_numeric',
        }

    # Categorical + numeric + top/max intent -> top-15 horizontal bar
    if cat_cols and num_cols and intent == 'top':
        x_col = num_cols[0]
        y_col = cat_cols[0]
        # Sort descending, take top 15
        df_sorted = df.sort_values(by=x_col, ascending=False).head(15)
        return {
            'chart_type': 'bar',
            'x_col': x_col,
            'y_col': y_col,
            'title': question or f'Top {min(15, len(df_sorted))} by {x_col}',
            'dataframe': df_sorted,
            'reason': 'top_bar',
            'orientation': 'horizontal',
        }

    # Proportion language + non-negative numeric -> pie
    if intent == 'proportion' and cat_cols and num_cols:
        # Check non-negative
        if (df[num_cols[0]].dropna() >= 0).all():
            return {
                'chart_type': 'pie',
                'x_col': cat_cols[0],
                'y_col': num_cols[0],
                'title': question or f'Proportion of {num_cols[0]} by {cat_cols[0]}',
                'dataframe': df,
                'reason': 'proportion_pie',
            }
        # If negative values exist -> fall through to bar

    # Categorical + numeric -> bar
    if cat_cols and num_cols:
        return {
            'chart_type': 'bar',
            'x_col': cat_cols[0],
            'y_col': num_cols[0],
            'title': question or f'{num_cols[0]} by {cat_cols[0]}',
            'dataframe': df,
            'reason': 'categorical_numeric',
        }

    # Numeric only -> histogram
    if num_cols:
        return {
            'chart_type': 'histogram',
            'x_col': num_cols[0],
            'y_col': None,
            'title': question or f'Distribution of {num_cols[0]}',
            'dataframe': df,
            'reason': 'numeric_only',
        }

    # Fallback
    return {
        'chart_type': 'bar',
        'x_col': df.columns[0] if len(df.columns) > 0 else None,
        'y_col': df.columns[1] if len(df.columns) > 1 else None,
        'title': question or 'Chart',
        'dataframe': df,
        'reason': 'fallback',
    }


def generate_chart_image(df: pd.DataFrame, question: str = '', chart_type: str = None) -> dict:
    """
    Generate a Plotly chart PNG from a DataFrame.

    Returns:
        {
            'success': bool,
            'chart_path': str|None,
            'chart_type': str,
            'error': str|None
        }
    """
    try:
        import plotly.express as px
        import plotly.graph_objects as go
        import kaleido  # noqa: F401 — ensure installed
    except ImportError as e:
        logger.error(f'Plotly/kaleido not installed: {e}')
        return {'success': False, 'chart_path': None, 'chart_type': 'none', 'error': str(e)}

    # Drop NaN rows for plotting
    df = df.dropna(how='all').copy()

    spec = select_chart(df, question=question)
    if chart_type:
        spec['chart_type'] = chart_type

    ctype = spec['chart_type']
    x_col = spec.get('x_col')
    y_col = spec.get('y_col')

    try:
        if ctype == 'stat':
            # Build a simple stat card as an HTML table embedded in a figure
            stat_val = df.iloc[0, 0] if len(df) > 0 else 'N/A'
            fig = go.Figure()
            fig.add_trace(go.Table(
                header=[],
                cells=dict(
                    values=[[str(stat_val)]],
                    align=['center'],
                    font=dict(size=48),
                    height=200,
                ),
            ))
            fig.update_layout(title=spec['title'], width=900, height=550, paper_bgcolor='white')

        elif ctype == 'line':
            fig = px.line(df, x=x_col, y=y_col, title=spec['title'])

        elif ctype == 'bar':
            orientation = spec.get('orientation', 'v')
            if orientation == 'horizontal':
                fig = px.bar(df, x=x_col, y=y_col, title=spec['title'], orientation='h')
            else:
                fig = px.bar(df, x=x_col, y=y_col, title=spec['title'])

        elif ctype == 'pie':
            fig = px.pie(df, names=x_col, values=y_col, title=spec['title'])

        elif ctype == 'scatter':
            fig = px.scatter(df, x=x_col, y=y_col, title=spec['title'])

        elif ctype == 'histogram':
            fig = px.histogram(df, x=x_col, title=spec['title'])

        else:
            fig = px.bar(df, x=x_col, y=y_col, title=spec['title'])

        chart_html = fig.to_html(include_plotlyjs='cdn', full_html=False)
        chart_json = fig.to_dict()

        return {
            'success': True,
            'chart_html': chart_html,
            'chart_json': chart_json,
            'chart_path': '',
            'chart_type': ctype,
            'error': None,
        }

    except Exception as e:
        logger.error(f"Chart generation failed: {e}")
        return {'success': False, 'chart_path': None, 'chart_type': ctype, 'error': str(e)}