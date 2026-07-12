"""
Views for the ai_engine app.

Provides endpoints for NL-to-SQL, question answering, and insight generation.
"""
import json
import logging
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from core.models import Dataset
from .nl_to_sql import generate_sql, execute_sql_with_retry, ask_and_execute, validate_sql
from .groq_client import get_groq_client

logger = logging.getLogger('ai_engine')


@api_view(['POST'])
def nl_to_sql(request):
    """
    Convert a natural-language question to SQL and optionally execute it.

    Request body:
    {
        "query": "What were total sales last quarter?",
        "schema_context": "Table: orders\\n  - id (int64)\\n...",  // optional if dataset_id given
        "dataset_id": 1,   // optional — loads schema_snapshot from Dataset
        "execute": true
    }
    """
    query_text = request.data.get('query', '').strip()
    schema_context = request.data.get('schema_context', '').strip() or None
    dataset_id = request.data.get('dataset_id')
    execute_flag = request.data.get('execute', False)

    if not query_text:
        return Response({'error': 'No query provided.'}, status=status.HTTP_400_BAD_REQUEST)

    dataset = None
    if dataset_id:
        try:
            dataset = Dataset.objects.get(pk=dataset_id)
        except Dataset.DoesNotExist:
            return Response({'error': f'Dataset {dataset_id} not found.'}, status=status.HTTP_404_NOT_FOUND)

    if not dataset and not schema_context:
        # Fall back to most recent dataset
        dataset = Dataset.objects.order_by('-created_at').first()
        if not dataset:
            return Response({
                'error': 'No schema_context or dataset_id provided, and no datasets exist.'
            }, status=status.HTTP_400_BAD_REQUEST)

    if execute_flag:
        result = ask_and_execute(query_text, dataset=dataset, schema_context=schema_context)
        return Response({
            'query': query_text,
            'sql': result.get('sql', ''),
            'error': result.get('error'),
            'cached': result.get('cached', False),
            'query_log_id': result.get('query_log_id'),
            'execution_result': result.get('execution_result'),
        })

    result = generate_sql(query_text, dataset=dataset, schema_context=schema_context)
    return Response({
        'query': query_text,
        'sql': result.get('sql', ''),
        'error': result.get('error'),
        'cached': result.get('cached', False),
        'query_log_id': result.get('query_log_id'),
    })


@api_view(['POST'])
def ask_question(request):
    """
    Ask a natural-language question about the data and get an AI answer.

    Request body:
    {
        "question": "What were our top 5 products by revenue?",
        "context": "Table: products\\n  - id (int64)\\n...",
        "sql_result": null
    }
    """
    question = request.data.get('question', '').strip()
    context = request.data.get('context', '').strip()
    sql_result = request.data.get('sql_result')

    if not question:
        return Response({'error': 'No question provided.'}, status=status.HTTP_400_BAD_REQUEST)
    if not context:
        return Response({'error': 'No context provided.'}, status=status.HTTP_400_BAD_REQUEST)

    client = get_groq_client()
    result = client.answer_question(question, context, sql_result)

    return Response({
        'question': question,
        'answer': result.get('answer', ''),
        'error': result.get('error'),
    })


@api_view(['POST'])
def get_insights(request):
    """
    Generate insights and recommendations from the available data schema.

    Request body:
    {
        "schema_context": "Table: sales...",
        "data_summary": "Total rows: 10000..."
    }
    """
    schema_context = request.data.get('schema_context', '').strip()
    data_summary = request.data.get('data_summary')

    if not schema_context:
        return Response({'error': 'No schema_context provided.'}, status=status.HTTP_400_BAD_REQUEST)

    client = get_groq_client()
    result = client.generate_insights(schema_context, data_summary)

    return Response({
        'insights': result.get('insights', ''),
        'error': result.get('error'),
    })