"""
Time-series forecasting module.

Provides daily resampling, moving-average fallback, and Prophet-based forecasting
with next-month total aggregation and confidence bands.
"""
import logging
import os
import uuid
from typing import Optional

import pandas as pd
import numpy as np
from django.conf import settings

logger = logging.getLogger('ai_engine')

# Chart export settings matching step 6 from chart_selector.py
CHARTS_DIR = os.path.join(
    settings.MEDIA_ROOT or os.path.join(settings.BASE_DIR, 'media'),
    'charts'
)
os.makedirs(CHARTS_DIR, exist_ok=True)

PROPHET_CHART_WIDTH = 900
PROPHET_CHART_HEIGHT = 550
PROPHET_CHART_SCALE = 2


def _resample_daily(df: pd.DataFrame, date_col: str, value_col: str) -> pd.DataFrame:
    """
    Resample time series to daily frequency and fill missing days with 0.
    """
    prophet_df = df[[date_col, value_col]].copy()
    prophet_df.columns = ['ds', 'y']
    prophet_df['ds'] = pd.to_datetime(prophet_df['ds'])
    prophet_df = prophet_df.dropna(subset=['ds', 'y'])
    prophet_df = prophet_df.sort_values('ds')
    prophet_df = prophet_df.set_index('ds')

    # Resample to daily
    daily = prophet_df.resample('D').sum()
    daily['y'] = daily['y'].fillna(0)
    daily = daily.reset_index()

    return daily


def _moving_average_forecast(daily_df: pd.DataFrame, periods: int = 30) -> dict:
    """
    Simple moving average fallback when data is insufficient for Prophet.
    Returns forecast dict with prediction intervals and trend chart.
    """
    y = daily_df['y'].values
    ds = daily_df['ds'].values

    window = min(7, len(y))
    ma = np.mean(y[-window:]) if len(y) > 0 else 0

    # Generate future dates for the next month
    last_date = pd.to_datetime(ds[-1])
    future_dates = pd.date_range(start=last_date + pd.Timedelta(days=1), periods=periods, freq='D')

    # Simple forecast = constant MA with ±20% as synthetic confidence band
    forecast_values = np.full(periods, ma)
    lower = forecast_values * 0.8
    upper = forecast_values * 1.2

    forecast_df = pd.DataFrame({
        'ds': future_dates,
        'yhat': forecast_values,
        'yhat_lower': lower,
        'yhat_upper': upper,
    })

    # Aggregate to next-month total (sum of forecasted daily values)
    next_month_total = float(np.sum(forecast_values))
    next_month_lower = float(np.sum(lower))
    next_month_upper = float(np.sum(upper))

    # Build trend chart with confidence band
    import plotly.graph_objects as go

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=daily_df['ds'], y=daily_df['y'],
        mode='lines+markers', name='Historical'
    ))
    fig.add_trace(go.Scatter(
        x=forecast_df['ds'], y=forecast_df['yhat'],
        mode='lines', name='Forecast (MA)', line=dict(dash='dash')
    ))
    fig.add_trace(go.Scatter(
        x=forecast_df['ds'], y=forecast_df['yhat_upper'],
        mode='lines', name='Upper Bound',
        line=dict(width=0), showlegend=False
    ))
    fig.add_trace(go.Scatter(
        x=forecast_df['ds'], y=forecast_df['yhat_lower'],
        mode='lines', name='Lower Bound',
        fill='tonexty', line=dict(width=0), showlegend=False
    ))
    fig.update_layout(
        title='Forecast (Moving Average Fallback)',
        width=PROPHET_CHART_WIDTH,
        height=PROPHET_CHART_HEIGHT,
    )

    chart_html = fig.to_html(include_plotlyjs='cdn', full_html=False)
    chart_json = fig.to_dict()

    png_path = None

    logger.info(f"Moving-average fallback used: {len(daily_df)} days, forecast_total={next_month_total:.2f}")

    return {
        'success': True,
        'method': 'moving_average',
        'confidence': 'low',
        'next_month_total': next_month_total,
        'next_month_lower': next_month_lower,
        'next_month_upper': next_month_upper,
        'historical_days': len(daily_df),
        'forecast_periods': periods,
        'chart_html': chart_html,
        'chart_json': chart_json,
        'chart_png_path': png_path,
    }


def _prophet_forecast(daily_df: pd.DataFrame, periods: int = 30) -> dict:
    """
    Prophet-based forecast when data has >= 60 days.
    Returns forecast dict with prediction intervals and trend chart.
    """
    try:
        from prophet import Prophet
    except ImportError:
        return {'success': False, 'error': 'Prophet is not installed.'}

    try:
        model = Prophet()
        model.fit(daily_df)

        future = model.make_future_dataframe(periods=periods)
        forecast = model.predict(future)

        # Aggregate only the forecasted tail to next-month total
        tail = forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].tail(periods)
        next_month_total = float(tail['yhat'].sum())
        next_month_lower = float(tail['yhat_lower'].sum())
        next_month_upper = float(tail['yhat_upper'].sum())

        # Build trend chart with confidence band
        import plotly.graph_objects as go

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=daily_df['ds'], y=daily_df['y'],
            mode='lines+markers', name='Historical'
        ))
        fig.add_trace(go.Scatter(
            x=forecast['ds'], y=forecast['yhat'],
            mode='lines', name='Forecast', line=dict(dash='dash')
        ))
        fig.add_trace(go.Scatter(
            x=forecast['ds'], y=forecast['yhat_upper'],
            mode='lines', name='Upper Bound',
            line=dict(width=0), showlegend=False
        ))
        fig.add_trace(go.Scatter(
            x=forecast['ds'], y=forecast['yhat_lower'],
            mode='lines', name='Lower Bound',
            fill='tonexty', line=dict(width=0), showlegend=False
        ))
        fig.update_layout(
            title='Forecast (Prophet)',
            width=PROPHET_CHART_WIDTH,
            height=PROPHET_CHART_HEIGHT,
        )

        chart_html = fig.to_html(include_plotlyjs='cdn', full_html=False)
        chart_json = fig.to_dict()

        png_path = None

        forecast_records = tail.to_dict(orient='records')
        for rec in forecast_records:
            rec['ds'] = str(pd.to_datetime(rec['ds']).date())

        logger.info(f"Prophet forecast: {len(daily_df)} days, next_month_total={next_month_total:.2f}")

        return {
            'success': True,
            'method': 'prophet',
            'confidence': 'high',
            'next_month_total': next_month_total,
            'next_month_lower': next_month_lower,
            'next_month_upper': next_month_upper,
            'historical_days': len(daily_df),
            'forecast_periods': periods,
            'chart_html': chart_html,
            'chart_json': chart_json,
            'chart_png_path': png_path,
            'forecast_records': forecast_records,
        }

    except Exception as e:
        logger.error(f"Prophet forecast failed: {e}")
        # Fall back to moving average if Prophet fails
        logger.info("Falling back to moving-average due to Prophet failure")
        return _moving_average_forecast(daily_df, periods=periods)


def forecast(data: list, columns: list, date_col: Optional[str] = None,
             value_col: Optional[str] = None, periods: int = 30) -> dict:
    """
    Main forecasting entry point.

    Behavior:
      - Resample to daily, fill missing days with 0.
      - < 60 days -> moving-average fallback, confidence = "low".
      - >= 60 days -> Prophet forecast, aggregate to next-month total, return bounds + confidence = "high".
      - Trend chart with confidence band.

    Args:
        data: List of rows (lists)
        columns: Column names
        date_col: Column name containing dates
        value_col: Column name containing values to forecast
        periods: Number of daily periods to forecast

    Returns:
        dict with forecast results, chart HTML, and metadata
    """
    if not data or not columns:
        return {'success': False, 'error': 'No data or columns provided.'}

    if len(data) < 2:
        return {'success': False, 'error': 'Not enough data points for forecasting.'}

    df = pd.DataFrame(data, columns=columns)

    if not date_col:
        for col in columns:
            if 'date' in col.lower() or 'time' in col.lower() or 'day' in col.lower():
                date_col = col
                break
        if not date_col:
            date_col = columns[0]

    if not value_col:
        for col in columns:
            if col != date_col and pd.api.types.is_numeric_dtype(df[col]):
                value_col = col
                break
        if not value_col and len(columns) > 1:
            value_col = columns[1]

    if not value_col:
        return {'success': False, 'error': 'Could not identify a value column for forecasting.'}

    try:
        daily_df = _resample_daily(df, date_col, value_col)
    except Exception as e:
        logger.error(f"Daily resampling failed: {e}")
        return {'success': False, 'error': f'Resampling failed: {e}'}

    if len(daily_df) == 0:
        return {'success': False, 'error': 'No valid data after resampling.'}

    if len(daily_df) < 60:
        result = _moving_average_forecast(daily_df, periods=periods)
    else:
        result = _prophet_forecast(daily_df, periods=periods)

    result['historical_days'] = len(daily_df)
    return result