"""
Quick test script for DRF API endpoints.
Requires a sample dataset to be uploaded first.
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import csv
import tempfile
from io import StringIO

# Create a small test CSV and upload it via the API
from django.test import Client
from django.core.files.uploadedfile import SimpleUploadedFile

client = Client()

# Build minimal CSV in memory
csv_file = StringIO()
writer = csv.writer(csv_file)
writer.writerow(['date', 'sales'])
for i in range(70):
    writer.writerow([f'2024-01-{i+1:02d}', 100 + i])
csv_content = csv_file.getvalue().encode('utf-8')

print("=" * 60)
print("POST /api/upload-dataset/")
print("=" * 60)

file_obj = SimpleUploadedFile('sales.csv', csv_content, content_type='text/csv')
resp = client.post('/api/upload-dataset/', {'file': file_obj}, format='multipart')
print(f"Status: {resp.status_code}")
print(f"Body: {resp.json()}")

print("\n" + "=" * 60)
print("GET /api/dataset-info/")
print("=" * 60)

resp = client.get('/api/dataset-info/')
print(f"Status: {resp.status_code}")
print(f"Body: {resp.json()}")

print("\n" + "=" * 60)
print("POST /api/ask/")
print("=" * 60)

question = "What are the total sales by date?"
resp = client.post('/api/ask/', data={
    'question': question,
    'execute': True,
}, content_type='application/json')
print(f"Status: {resp.status_code}")
body = resp.json()
print(f"Status field: {body.get('status')}")
print(f"Error: {body.get('error')}")
print(f"SQL: {body.get('sql')}")
print(f"Insights: {body.get('insights')}")
print(f"Recommendations: {body.get('recommendations')}")
print(f"Forecast confidence: {body.get('forecast_data', {}).get('confidence')}")
print(f"Chart type: {body.get('chart_type')}")

print("\n" + "=" * 60)
print("Done")
print("=" * 60)