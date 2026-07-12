import json
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .models import Dataset, QueryLog, Report
from .serializers import DatasetSerializer, QueryLogSerializer, ReportSerializer


@api_view(['GET'])
def health_check(request):
    return Response({'status': 'ok', 'service': 'AI Business Intelligence Assistant'})


@api_view(['GET', 'DELETE'])
def dataset_list(request):
    if request.method == 'GET':
        datasets = Dataset.objects.all()
        serializer = DatasetSerializer(datasets, many=True)
        return Response(serializer.data)
    elif request.method == 'DELETE':
        Dataset.objects.all().delete()
        return Response({'message': 'All datasets cleared.'})


@api_view(['GET'])
def dataset_detail(request, pk):
    try:
        dataset = Dataset.objects.get(pk=pk)
    except Dataset.DoesNotExist:
        return Response({'error': 'Dataset not found.'}, status=status.HTTP_404_NOT_FOUND)
    serializer = DatasetSerializer(dataset)
    return Response(serializer.data)


@api_view(['GET'])
def query_log_list(request):
    queries = QueryLog.objects.all()
    serializer = QueryLogSerializer(queries, many=True)
    return Response(serializer.data)


@api_view(['GET'])
def report_list(request):
    reports = Report.objects.all()
    serializer = ReportSerializer(reports, many=True)
    return Response(serializer.data)