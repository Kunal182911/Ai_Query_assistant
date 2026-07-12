"""
Unified ask pipeline and supporting API views.

Stages:
  1. cache check
  2. SQL generation
  3. SQL validation
  4. SQL execution
  5. chart/forecast selection
  6. insight/recommendation generation

Each stage runs in try/except with partial-success support.
QueryLog is created/updated at every stage.
NaN/Infinity values are converted to None.
Response always includes status and error fields.
"""
import hashlib
import json
import math
import os
import logging
from datetime import datetime

import pandas as pd
import numpy as np
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

from .models import Dataset, QueryLog, Report
from .serializers import QueryLogSerializer
from data_engine.db_utils import execute_readonly_query
from data_engine.cleaner import detect_and_read_file, clean_dataframe, UnsupportedFileError
from data_engine.loader import load_dataset
from ai_engine.nl_to_sql import generate_sql, validate_sql, execute_sql_with_retry
from ai_engine.chart_selector import generate_chart_image
from ai_engine.forecaster import forecast as run_forecast
from ai_engine.insight_generator import generate_insights, generate_recommendations
from reports.generators import generate_pdf_report

logger = logging.getLogger('core')


def _sanitize_value(v):
    """Convert NaN/Infinity to None."""
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return None
    return v


def _sanitize_data(data):
    """Recursively sanitize floats in data structures."""
    if isinstance(data, dict):
        return {k: _sanitize_data(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_sanitize_data(v) for v in data]
    return _sanitize_value(data)


def _question_hash(question: str) -> str:
    return hashlib.sha256(question.strip().lower().encode('utf-8')).hexdigest()


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def upload_dataset(request):
    """Upload a CSV/Excel file, clean it, load to DB, return cleaning_report."""
    file = request.FILES.get('file')
    if not file:
        return Response({'status': 'error', 'error': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)

    filename = file.name
    file_bytes = file.read()

    if len(file_bytes) > 20 * 1024 * 1024:
        return Response({'status': 'error', 'error': f'File size {len(file_bytes) / 1024 / 1024:.1f} MB exceeds the 20 MB limit.'}, status=status.HTTP_400_BAD_REQUEST)

    upload_dir = os.path.join(settings.MEDIA_ROOT, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    safe_name = f"{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}_{filename.replace(' ', '_')}"
    temp_path = os.path.join(upload_dir, safe_name + '_original')

    with open(temp_path, 'wb') as f:
        f.write(file_bytes)

    try:
        df = detect_and_read_file(temp_path)
        df, cleaning_report = clean_dataframe(df)
    except UnsupportedFileError as e:
        logger.error(f"Unsupported file: {e}")
        try:
            os.remove(temp_path)
        except OSError:
            pass
        return Response({'status': 'error', 'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        logger.error(f"Cleaning pipeline failed: {e}")
        try:
            os.remove(temp_path)
        except OSError:
            pass
        return Response({'status': 'error', 'error': f'Data cleaning failed: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        os.remove(temp_path)
    except OSError:
        pass

    cleaned_path = os.path.join(upload_dir, safe_name + '_cleaned.csv')
    df.to_csv(cleaned_path, index=False)

    table_name = f"dataset_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        load_dataset(cleaned_path, table_name=table_name)
    except Exception as e:
        logger.error(f"DB load failed: {e}")
        return Response({'status': 'error', 'error': f'Database load failed: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    columns = list(df.columns)
    row_count = len(df)
    column_count = len(columns)
    schema_snapshot = {
        'columns': columns,
        'dtypes': {col: str(df[col].dtype) for col in columns},
        'row_count': row_count,
        'column_count': column_count,
    }

    dataset = Dataset.objects.create(
        name=filename,
        uploaded_file=cleaned_path,
        table_name=table_name,
        schema_snapshot=schema_snapshot,
        cleaning_report=cleaning_report,
    )

    logger.info(f"Dataset saved: id={dataset.id}, name={filename}, rows={row_count}, cols={column_count}")

    return Response({
        'status': 'completed',
        'dataset_id': dataset.id,
        'name': filename,
        'table_name': table_name,
        'row_count': row_count,
        'column_count': column_count,
        'columns': columns,
        'dtypes': schema_snapshot['dtypes'],
        'schema_snapshot': schema_snapshot,
        'cleaning_report': cleaning_report,
        'file_url': f"/media/uploads/{os.path.basename(dataset.uploaded_file.name)}" if dataset.uploaded_file else '',
    }, status=status.HTTP_201_CREATED)


@csrf_exempt
@api_view(['GET'])
@permission_classes([AllowAny])
def dataset_info(request):
    """Return current dataset name, row count, cleaning summary."""
    dataset = Dataset.objects.order_by('-created_at').first()
    if not dataset:
        return Response({'status': 'error', 'error': 'No datasets found.'}, status=status.HTTP_404_NOT_FOUND)

    schema = dataset.schema_snapshot or {}
    cleaning = dataset.cleaning_report or {}

    return Response({
        'status': 'completed',
        'dataset_id': dataset.id,
        'name': dataset.name,
        'table_name': dataset.table_name,
        'row_count': schema.get('row_count', 0),
        'column_count': schema.get('column_count', 0),
        'cleaning_report': cleaning,
        'created_at': dataset.created_at.isoformat(),
        'file_url': f"/media/uploads/{os.path.basename(dataset.uploaded_file.name)}" if dataset.uploaded_file else '',
    })


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def ask(request):
    """
    Main AI pipeline: cache → SQL gen → validate → execute → chart/forecast → insights/recommendations.
    Consistent JSON shape with status/error always present.
    execution_result is always a dict: {columns, rows, row_count}
    """
    question = request.data.get('question', '').strip()
    dataset_id = request.data.get('dataset_id')
    execute_sql_flag = request.data.get('execute', True)

    if not question:
        return Response({'status': 'error', 'error': 'No question provided.'}, status=status.HTTP_400_BAD_REQUEST)

    # Resolve dataset
    dataset = None
    if dataset_id:
        try:
            dataset = Dataset.objects.get(pk=dataset_id)
        except Dataset.DoesNotExist:
            return Response({'status': 'error', 'error': f'Dataset {dataset_id} not found.'}, status=status.HTTP_404_NOT_FOUND)
    if not dataset:
        dataset = Dataset.objects.order_by('-created_at').first()
        if not dataset:
            return Response({'status': 'error', 'error': 'No dataset available.'}, status=status.HTTP_400_BAD_REQUEST)

    schema_context = ""
    try:
        schema_text = f"Table: {dataset.table_name}\n"
        for col, dtype in (dataset.schema_snapshot.get('dtypes') or {}).items():
            schema_text += f"  - {col} ({dtype})\n"
        schema_context = schema_text
    except Exception:
        schema_context = ""

    qhash = _question_hash(question)

    # Stage 1: cache check — use filter to avoid MultipleObjectsReturned on duplicate hashes
    qlog = QueryLog.objects.filter(question_hash=qhash).order_by('-created_at').first()
    if qlog is None:
        created = True
        qlog = QueryLog.objects.create(
            question=question,
            question_hash=qhash,
            status='pending',
            sql_generated='',
            result_json='{}',
            chart_path='',
            chart_type='',
            insight_text='',
            recommendations=[],
            forecast_data={},
            error_message='',
        )
    else:
        created = False

    if not created and qlog.status == 'completed' and qlog.sql_generated:
        # Return cached result — execution_result is always {columns, rows, row_count}
        try:
            cached_exec = json.loads(qlog.result_json or '{}')
            if not isinstance(cached_exec, dict):
                # Legacy data: bare list stored; wrap it
                cached_exec = {'columns': [], 'rows': cached_exec, 'row_count': len(cached_exec)}
        except (json.JSONDecodeError, TypeError):
            cached_exec = {'columns': [], 'rows': [], 'row_count': 0}

        cached = {
            'status': 'completed',
            'id': qlog.id,
            'question': qlog.question,
            'sql': qlog.sql_generated,
            'execution_result': cached_exec,
            'chart_type': qlog.chart_type,
            'chart_html': qlog.chart_path or '',
            'insights': qlog.insight_text,
            'recommendations': qlog.recommendations,
            'forecast_data': qlog.forecast_data or {},
            'cached': True,
            'error': None,
        }
        return Response(_sanitize_data(cached))

    payload = {
        'status': 'ok',
        'id': qlog.id,
        'question': question,
        'dataset_id': dataset.id,
        'dataset_name': dataset.name,
        'cached': False,
        'sql': '',
        'execution_result': {'columns': [], 'rows': [], 'row_count': 0},
        'chart_type': '',
        'chart_html': '',
        'chart_json': None,
        'insights': '',
        'recommendations': [],
        'forecast_data': {},
        'error': None,
    }

    try:
        # Stage 2: SQL generation
        gen = generate_sql(question=question, dataset=dataset, schema_context=schema_context)
        sql = (gen.get('sql') or '').strip()
        gen_error = gen.get('error')
        qlog.sql_generated = sql
        qlog.status = 'sql_generated'
        qlog.error_message = gen_error or ''
        qlog.save()
        payload['sql'] = sql
        if gen_error:
            payload['status'] = 'partial'
            payload['error'] = gen_error
            return Response(_sanitize_data(payload))
    except Exception as e:
        logger.exception("SQL generation stage failed")
        qlog.status = 'error'
        qlog.error_message = str(e)
        qlog.save()
        payload['status'] = 'error'
        payload['error'] = str(e)
        return Response(_sanitize_data(payload))

    try:
        # Stage 3: validate SQL
        is_valid, val_err = validate_sql(sql)
        if not is_valid:
            qlog.status = 'error'
            qlog.error_message = val_err
            qlog.save()
            payload['status'] = 'error'
            payload['error'] = val_err
            return Response(_sanitize_data(payload))
    except Exception as e:
        logger.exception("SQL validation stage failed")
        qlog.status = 'error'
        qlog.error_message = str(e)
        qlog.save()
        payload['status'] = 'error'
        payload['error'] = str(e)
        return Response(_sanitize_data(payload))

    if not execute_sql_flag:
        payload['status'] = 'completed'
        qlog.status = 'completed'
        qlog.save()
        return Response(_sanitize_data(payload))

    exec_result = {'success': False, 'columns': [], 'rows': [], 'row_count': 0, 'error': None}
    try:
        # Stage 4: execute SQL with retry
        exec_result = execute_sql_with_retry(
            sql,
            question=question,
            schema_context=schema_context,
            query_log_id=qlog.id,
        )
        qlog.status = 'executed'
        # Store the full execution result as a dict (columns + rows) so cache is complete
        exec_payload = {
            'columns': exec_result.get('columns', []),
            'rows': exec_result.get('rows', []),
            'row_count': exec_result.get('row_count', len(exec_result.get('rows', []))),
        }
        qlog.result_json = json.dumps(_sanitize_data(exec_payload))
        qlog.save()
        payload['execution_result'] = exec_payload
        if exec_result.get('error'):
            payload['status'] = 'partial'
            payload['error'] = exec_result['error']
            return Response(_sanitize_data(payload))
    except Exception as e:
        logger.exception("SQL execution stage failed")
        qlog.status = 'error'
        qlog.error_message = str(e)
        qlog.save()
        payload['status'] = 'error'
        payload['error'] = str(e)
        return Response(_sanitize_data(payload))

    try:
        # Stage 5: chart/forecast selection
        exec_rows = exec_result.get('rows', [])
        exec_columns = exec_result.get('columns', [])
        df = pd.DataFrame(exec_rows, columns=exec_columns)
        if not df.empty and len(df) > 1:
            try:
                chart_spec = generate_chart_image(df, question=question)
                if chart_spec.get('success'):
                    qlog.chart_path = chart_spec.get('chart_path', '')
                    qlog.chart_type = chart_spec.get('chart_type', '')
                    payload['chart_html'] = chart_spec.get('chart_html', '')
                    payload['chart_json'] = chart_spec.get('chart_json', None)
                    payload['chart_type'] = qlog.chart_type
            except Exception as e:
                logger.warning(f"Chart generation skipped: {e}")

            # Forecast if date + numeric detected
            try:
                col_types = {}
                for col in df.columns:
                    try:
                        if pd.api.types.is_datetime64_any_dtype(df[col]):
                            col_types[col] = 'date'
                        elif pd.api.types.is_numeric_dtype(df[col]):
                            col_types[col] = 'numeric'
                        else:
                            col_types[col] = 'other'
                    except Exception:
                        col_types[col] = 'other'
                date_cols = [c for c, t in col_types.items() if t == 'date']
                num_cols = [c for c, t in col_types.items() if t == 'numeric']
                if date_cols and num_cols:
                    fcast = run_forecast(
                        df[[date_cols[0], num_cols[0]]].values.tolist(),
                        [date_cols[0], num_cols[0]],
                        date_col=date_cols[0],
                        value_col=num_cols[0],
                        periods=30,
                    )
                    if fcast.get('success'):
                        qlog.forecast_data = _sanitize_data({
                            'method': fcast.get('method'),
                            'confidence': fcast.get('confidence'),
                            'next_month_total': fcast.get('next_month_total'),
                            'next_month_lower': fcast.get('next_month_lower'),
                            'next_month_upper': fcast.get('next_month_upper'),
                            'chart_html': fcast.get('chart_html'),
                            'chart_png_path': fcast.get('chart_png_path'),
                            'historical_days': fcast.get('historical_days'),
                            'forecast_periods': fcast.get('forecast_periods'),
                        })
            except Exception as e:
                logger.warning(f"Forecast stage skipped: {e}")
        qlog.status = 'completed'
        qlog.save()
    except Exception as e:
        logger.exception("Chart/forecast stage failed")
        qlog.status = 'partial'
        qlog.error_message = str(e)
        qlog.save()
        payload['status'] = 'partial'
        payload['error'] = str(e)

    exec_rows = exec_result.get('rows', [])
    exec_columns = exec_result.get('columns', [])

    try:
        # Stage 6: insights
        insights = generate_insights(question, exec_rows, exec_columns, schema_context=schema_context)
        qlog.insight_text = insights.get('insights') or ''
        qlog.save()
        payload['insights'] = insights.get('insights') or ''
        if insights.get('error'):
            payload['status'] = 'partial' if payload['status'] == 'ok' else payload['status']
            payload['error'] = insights['error'] if not payload.get('error') else payload['error']
    except Exception as e:
        logger.exception("Insight generation failed")
        insights = {}
        payload['insights'] = ''

    try:
        # Stage 7: recommendations
        recs = generate_recommendations(question, exec_rows, exec_columns, insights.get('insights', ''))
        qlog.recommendations = recs.get('recommendations') or ''
        qlog.save()
        payload['recommendations'] = recs.get('recommendations') or ''
    except Exception as e:
        logger.exception("Recommendation generation failed")
        payload['recommendations'] = ''

    # Attach forecast if available
    if qlog.forecast_data:
        payload['forecast_data'] = qlog.forecast_data

    payload['status'] = 'completed'
    return Response(_sanitize_data(payload))


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def generate_report(request, query_log_id):
    """Generate PDF report for a QueryLog and return download URL."""
    try:
        qlog = QueryLog.objects.get(pk=query_log_id)
    except QueryLog.DoesNotExist:
        return Response({'status': 'error', 'error': 'QueryLog not found.'}, status=status.HTTP_404_NOT_FOUND)

    try:
        # Build simple HTML report
        html = f"""
        <html><head><title>Report</title></head><body>
        <h1>BI Report</h1>
        <p><strong>Question:</strong> {qlog.question}</p>
        <p><strong>SQL:</strong></p>
        <pre>{qlog.sql_generated or ''}</pre>
        <h2>Insights</h2>
        <p>{qlog.insight_text or 'No insights generated.'}</p>
        <h2>Recommendations</h2>
        <p>{qlog.recommendations or 'No recommendations.'}</p>
        </body></html>
        """
        filename = f"report_{qlog.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        pdf = generate_pdf_report(html, filename=filename)
        if not pdf.get('success'):
            return Response({'status': 'error', 'error': pdf.get('error')}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        import base64
        from django.core.files.base import ContentFile
        pdf_data = base64.b64decode(pdf['pdf_base64'])
        
        report = Report.objects.create(query_log=qlog)
        report.pdf_file.save(filename, ContentFile(pdf_data))
        return Response({'status': 'completed', 'report_id': report.id, 'filename': os.path.basename(report.pdf_file.name)})
    except Exception as e:
        logger.exception("Report generation failed")
        return Response({'status': 'error', 'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
