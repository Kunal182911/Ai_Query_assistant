"""
Quick test script for insight_generator.py
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import pandas as pd
from ai_engine.insight_generator import generate_insights, generate_recommendations, summarize_dataframe

# Sample data: sales by region
data = [
    ['North', 1000, 50],
    ['South', 1500, 75],
    ['East', 800, 40],
    ['West', 1200, 60],
    ['North', 900, 45],
    ['South', 1700, 85],
    ['East', 750, 37],
    ['West', 1300, 65],
]
columns = ['region', 'revenue', 'units']

df = pd.DataFrame(data, columns=columns)

print("=" * 60)
print("Data Summary")
print("=" * 60)
summary = summarize_dataframe(df)
print(f"Shape: {summary['shape']}")
print(f"\nDescribe:\n{summary['describe']}")
print(f"\nTop rows:\n{summary['top_rows']}")

print("\n" + "=" * 60)
print("Test 1: generate_insights")
print("=" * 60)

question = "What are the revenue trends by region?"
insights_result = generate_insights(question, data, columns, temperature=0.3)

print(f"Error: {insights_result.get('error')}")
print(f"Insights:\n{insights_result.get('insights')}")

print("\n" + "=" * 60)
print("Test 2: generate_recommendations (auto dimension)")
print("=" * 60)

recs_result = generate_recommendations(question, data, columns, insights_result.get('insights', ''))

print(f"Error: {recs_result.get('error')}")
print(f"Recommendations:\n{recs_result.get('recommendations')}")

print("\n" + "=" * 60)
print("Done")
print("=" * 60)