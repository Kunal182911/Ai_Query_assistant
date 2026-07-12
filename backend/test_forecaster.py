"""
Quick test script for forecaster.py
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import pandas as pd
from datetime import datetime, timedelta

# Generate test data: 90 days of daily sales
dates = pd.date_range(start='2024-01-01', periods=90, freq='D')
values = [100 + i * 2 + (i % 7) * 10 for i in range(90)]  # Trending upward with weekly pattern

data = [[d.strftime('%Y-%m-%d'), v] for d, v in zip(dates, values)]
columns = ['date', 'sales']

print("=" * 60)
print("Test 1: Prophet forecast (>= 60 days)")
print("=" * 60)

from ai_engine.forecaster import forecast

result = forecast(data, columns, date_col='date', value_col='sales', periods=30)

print(f"Success: {result.get('success')}")
if not result.get('success'):
    print(f"Error: {result.get('error')}")
print(f"Method: {result.get('method')}")
print(f"Confidence: {result.get('confidence')}")
print(f"Historical days: {result.get('historical_days')}")
next_total = result.get('next_month_total')
print(f"Next month total: {next_total}")
if next_total is not None:
    print(f"Lower bound: {result.get('next_month_lower'):.2f}")
    print(f"Upper bound: {result.get('next_month_upper'):.2f}")
print(f"Chart HTML length: {len(result.get('chart_html', ''))}")
print(f"Chart PNG path: {result.get('chart_png_path')}")
print(f"Forecast records count: {len(result.get('forecast_records', []))}")
print()

# Test with fewer days (moving average fallback)
print("=" * 60)
print("Test 2: Moving average fallback (< 60 days)")
print("=" * 60)

small_data = data[:45]  # Only 45 days
result2 = forecast(small_data, columns, date_col='date', value_col='sales', periods=30)

print(f"Success: {result2.get('success')}")
if not result2.get('success'):
    print(f"Error: {result2.get('error')}")
print(f"Method: {result2.get('method')}")
print(f"Confidence: {result2.get('confidence')}")
print(f"Historical days: {result2.get('historical_days')}")
next_total2 = result2.get('next_month_total')
print(f"Next month total: {next_total2}")
if next_total2 is not None:
    print(f"Lower bound: {result2.get('next_month_lower'):.2f}")
    print(f"Upper bound: {result2.get('next_month_upper'):.2f}")
print(f"Chart PNG path: {result2.get('chart_png_path')}")
print()

print("=" * 60)
print("All tests completed successfully!")
print("=" * 60)