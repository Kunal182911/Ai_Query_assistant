"""
Views for the reports app.

Provides endpoints for chart generation, forecasting, and PDF reports.
"""
import json
import os
import logging
import base64
from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .generators import generate_chart, generate_forecast, generate_pdf_report
from core.models import QueryLog, Report

logger = logging.getLogger('reports')


@api_view(['POST'])
def create_chart(request):
    """
    Generate a chart from provided data.

    Request body:
    {
        "data": [[...], ...],
        "columns": ["col1", "col2"],
        "chart_type": "bar|line|pie|scatter|histogram",
        "title": "My Chart",
        "x_col": "col1",
        "y_col": "col2",
        "query_log_id": 1
    }
    """
    data = request.data.get('data', [])
    columns = request.data.get('columns', [])
    chart_type = request.data.get('chart_type', 'bar')
    title = request.data.get('title', 'Chart')
    x_col = request.data.get('x_col')
    y_col = request.data.get('y_col')
    query_log_id = request.data.get('query_log_id')

    if not data or not columns:
        return Response({'error': 'Data and columns are required.'}, status=status.HTTP_400_BAD_REQUEST)

    result = generate_chart(data, columns, chart_type, title, x_col, y_col)

    # Save report as chart_path on QueryLog
    if result.get('success') and query_log_id:
        try:
            query_log = QueryLog.objects.get(pk=query_log_id)
            query_log.chart_path = json.dumps({'chart_type': chart_type, 'title': title, 'columns': columns})
            query_log.chart_type = chart_type
            query_log.save()
        except QueryLog.DoesNotExist:
            pass

    return Response(result)


@api_view(['POST'])
def create_forecast(request):
    """
    Generate a time-series forecast.

    Request body:
    {
        "data": [[...], ...],
        "columns": ["date", "value"],
        "date_col": "date",
        "value_col": "value",
        "periods": 30,
        "query_log_id": 1
    }
    """
    data = request.data.get('data', [])
    columns = request.data.get('columns', [])
    date_col = request.data.get('date_col')
    value_col = request.data.get('value_col')
    periods = request.data.get('periods', 30)
    query_log_id = request.data.get('query_log_id')

    if not data or not columns:
        return Response({'error': 'Data and columns are required.'}, status=status.HTTP_400_BAD_REQUEST)

    result = generate_forecast(data, columns, date_col, value_col, periods)

    if result.get('success') and query_log_id:
        try:
            query_log = QueryLog.objects.get(pk=query_log_id)
            query_log.forecast_data = result.get('forecast', [])
            query_log.save()
        except QueryLog.DoesNotExist:
            pass

    return Response(result)


@api_view(['POST'])
def create_pdf(request):
    """
    Generate a PDF report from HTML content and create a Report record.

    Request body:
    {
        "html_content": "<html>...</html>",
        "filename": "report.pdf",
        "query_log_id": 1
    }
    """
    html_content = request.data.get('html_content', '')
    filename = request.data.get('filename', 'report.pdf')
    query_log_id = request.data.get('query_log_id')

    if not html_content:
        return Response({'error': 'HTML content is required.'}, status=status.HTTP_400_BAD_REQUEST)

    result = generate_pdf_report(html_content, filename)

    if result.get('success') and query_log_id:
        try:
            query_log = QueryLog.objects.get(pk=query_log_id)
            # Save the PDF to the filesystem and create a Report record
            pdf_dir = os.path.join(settings.MEDIA_ROOT, 'reports')
            os.makedirs(pdf_dir, exist_ok=True)
            pdf_path = os.path.join(pdf_dir, filename)
            pdf_bytes = base64.b64decode(result['pdf_base64'])
            with open(pdf_path, 'wb') as f:
                f.write(pdf_bytes)

            report = Report.objects.create(
                query_log=query_log,
                pdf_file=pdf_path,
            )
            result['report_id'] = report.pk
        except QueryLog.DoesNotExist:
            pass

    return Response(result)
