"""
Report generators for charts, PDFs, and forecasts.

Uses Plotly for interactive charts, xhtml2pdf for PDF generation,
and Prophet for time-series forecasting.
"""
import logging
import json
import os
import base64
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from io import BytesIO
from django.conf import settings

logger = logging.getLogger('reports')


def generate_chart(data: list, columns: list, chart_type: str = 'bar',
                   title: str = 'Chart', x_col: str = None, y_col: str = None) -> dict:
    """
    Generate a Plotly chart from data and return JSON spec + base64 PNG.

    Args:
        data: List of rows (lists)
        columns: Column names
        chart_type: 'bar', 'line', 'pie', 'scatter', 'histogram'
        title: Chart title
        x_col: Column name for x-axis
        y_col: Column name for y-axis

    Returns:
        dict with 'chart_json' (Plotly JSON), 'chart_html', and optionally 'png_base64'
    """
    df = pd.DataFrame(data, columns=columns)

    # Auto-select columns if not specified
    if not x_col and len(columns) > 0:
        x_col = columns[0]
    if not y_col and len(columns) > 1:
        y_col = columns[1]

    try:
        if chart_type == 'bar':
            fig = px.bar(df, x=x_col, y=y_col, title=title)
        elif chart_type == 'line':
            fig = px.line(df, x=x_col, y=y_col, title=title)
        elif chart_type == 'pie':
            fig = px.pie(df, names=x_col, values=y_col, title=title)
        elif chart_type == 'scatter':
            fig = px.scatter(df, x=x_col, y=y_col, title=title)
        elif chart_type == 'histogram':
            fig = px.histogram(df, x=x_col, title=title)
        else:
            fig = px.bar(df, x=x_col, y=y_col, title=title)

        # Convert to JSON
        chart_json = json.loads(fig.to_json())

        # Generate HTML
        chart_html = fig.to_html(include_plotlyjs='cdn', full_html=False)

        # Try to generate PNG via kaleido
        png_base64 = None
        try:
            img_bytes = fig.to_image(format="png", engine="kaleido")
            png_base64 = base64.b64encode(img_bytes).decode('utf-8')
        except Exception as e:
            logger.warning(f"Kaleido PNG generation failed (may need system install): {e}")

        logger.info(f"Chart generated: type={chart_type}, title='{title}', rows={len(df)}")
        return {
            'success': True,
            'chart_json': chart_json,
            'chart_html': chart_html,
            'png_base64': png_base64,
            'row_count': len(df),
        }
    except Exception as e:
        logger.error(f"Chart generation failed: {e}")
        return {'success': False, 'error': str(e)}


def generate_forecast(data: list, columns: list, date_col: str = None,
                      value_col: str = None, periods: int = 30) -> dict:
    """
    Generate a time-series forecast using Prophet.

    Args:
        data: List of rows (lists)
        columns: Column names
        date_col: Column name containing dates
        value_col: Column name containing values to forecast
        periods: Number of periods to forecast into the future

    Returns:
        dict with forecast results and chart HTML
    """
    try:
        from prophet import Prophet
    except ImportError:
        return {'success': False, 'error': 'Prophet is not installed.'}

    df = pd.DataFrame(data, columns=columns)

    if not date_col:
        # Find a date-like column
        for col in columns:
            if 'date' in col.lower() or 'time' in col.lower() or 'day' in col.lower():
                date_col = col
                break
        if not date_col:
            date_col = columns[0]

    if not value_col:
        # Find a numeric column
        for col in columns:
            if col != date_col and df[col].dtype in ['int64', 'float64']:
                value_col = col
                break
        if not value_col and len(columns) > 1:
            value_col = columns[1]

    if not value_col:
        return {'success': False, 'error': 'Could not identify a value column for forecasting.'}

    try:
        # Prepare data for Prophet
        prophet_df = df[[date_col, value_col]].copy()
        prophet_df.columns = ['ds', 'y']
        prophet_df['ds'] = pd.to_datetime(prophet_df['ds'])
        prophet_df = prophet_df.dropna()

        if len(prophet_df) < 2:
            return {'success': False, 'error': 'Not enough data points for forecasting.'}

        # Train Prophet model
        model = Prophet()
        model.fit(prophet_df)

        # Create future dataframe
        future = model.make_future_dataframe(periods=periods)
        forecast = model.predict(future)

        # Build chart: historical + forecast
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=prophet_df['ds'], y=prophet_df['y'],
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
        fig.update_layout(title=f'Forecast for {value_col} (next {periods} periods)')

        chart_html = fig.to_html(include_plotlyjs='cdn', full_html=False)
        chart_json = json.loads(fig.to_json())

        # Extract forecast data for response
        forecast_data = forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].tail(periods)
        forecast_records = forecast_data.to_dict(orient='records')
        # Convert Timestamps to strings
        for rec in forecast_records:
            rec['ds'] = str(rec['ds'].date())

        logger.info(f"Forecast generated: {len(prophet_df)} historical points, {periods} future periods.")
        return {
            'success': True,
            'chart_html': chart_html,
            'chart_json': chart_json,
            'forecast': forecast_records,
            'historical_periods': len(prophet_df),
            'forecast_periods': periods,
        }
    except Exception as e:
        logger.error(f"Forecast generation failed: {e}")
        return {'success': False, 'error': str(e)}


def generate_pdf_report(html_content: str, filename: str = 'report.pdf') -> dict:
    """
    Generate a PDF report from HTML content using xhtml2pdf.

    Args:
        html_content: Full HTML document string
        filename: Output filename

    Returns:
        dict with 'success', 'pdf_base64', 'filename'
    """
    try:
        from xhtml2pdf import pisa
    except ImportError:
        return {'success': False, 'error': 'xhtml2pdf is not installed.'}

    try:
        pdf_bytes = BytesIO()
        result = pisa.CreatePDF(src=html_content, dest=pdf_bytes)
        if result.err:
            raise Exception('xhtml2pdf reported errors during PDF generation')
        pdf_bytes.seek(0)
        pdf_base64 = base64.b64encode(pdf_bytes.read()).decode('utf-8')
        logger.info(f"PDF generated: {len(pdf_base64)} bytes (base64), filename={filename}")
        return {
            'success': True,
            'pdf_base64': pdf_base64,
            'filename': filename,
            'size_bytes': len(pdf_base64),
        }
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        return {'success': False, 'error': str(e)}