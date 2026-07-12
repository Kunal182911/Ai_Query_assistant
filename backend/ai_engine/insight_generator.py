"""
Insight and recommendation generator using Gemini.

Provides data summarization, grounded insight generation, and dimension-aware
recommendations with strict prompt engineering.
"""
import logging
import time
import json
import pandas as pd
import numpy as np

from django.conf import settings
from .groq_client import get_groq_client

logger = logging.getLogger('ai_engine')


def _dataframe_to_records(data: list, columns: list) -> pd.DataFrame:
    """Convert list-of-lists data to a DataFrame for analysis."""
    if not data or not columns:
        return pd.DataFrame()
    return pd.DataFrame(data, columns=columns)


def summarize_dataframe(df: pd.DataFrame, top_n: int = 10) -> dict:
    """
    Create a compact summary of a DataFrame:
      - shape
      - .describe() for numeric columns
      - top N rows
    """
    if df.empty:
        return {'shape': (0, 0), 'describe': '', 'top_rows': ''}

    shape = df.shape
    desc = df.describe(include=np.number).to_string()

    # Limit top rows to top_n and stringify
    top = df.head(top_n)
    top_rows = top.to_string(index=False)

    return {
        'shape': shape,
        'describe': desc,
        'top_rows': top_rows,
    }


def _build_insight_prompt(question: str, summary: dict, schema_context: str = '', top_n: int = 10) -> str:
    """
    Build a strict prompt for grounded insight generation.
    Requires citing concrete numbers and labels unconfirmed hypotheses.
    """
    schema_section = f"\nData Schema:\n{schema_context}\n" if schema_context else ""
    prompt = f"""You are an AI business intelligence assistant. Generate concise, data-grounded insights from the provided summary. Rules:
1. Ground every claim in the concrete numbers shown below.
2. If a hypothesis is not directly supported by the numbers, label it explicitly as "Unconfirmed hypothesis: ...".
3. State the exact column name when referencing data.
4. Do not add external knowledge; rely strictly on the provided summary.
5. Cite specific values (e.g., "mean=123.4", "max=987", "rows=1,234").

User Question: {question}

Data Summary:
- Shape: {summary['shape']}
- Describe (numeric):
{summary['describe']}
- Top {summary['top_rows'].split(chr(10)).__len__()} rows:
{summary['top_rows']}
{schema_section}
Insights (3-5 bullets):"""
    return prompt


def _build_recommendation_prompt(question: str, dimension: str, summary: dict, insights: str) -> str:
    """
    Build a prompt for generating 2-3 actionable recommendations
    tied to the question's primary dimension.
    """
    prompt = f"""You are an AI business intelligence assistant. Based on the insights and data summary, provide 2-3 actionable recommendations that are tied to the dimension "{dimension}" from the user's question. Each recommendation must reference a concrete number from the summary.

User Question: {question}
Primary Dimension: {dimension}

Insights Already Provided:
{insights}

Data Summary:
{summary}

Recommendations (2-3 bullets):"""
    return prompt


def generate_insights(question: str, data: list, columns: list, schema_context: str = '',
                      temperature: float = 0.3) -> dict:
    """
    Generate grounded insights from query results.

    Args:
        question: The original user question.
        data: List of rows (lists).
        columns: Column names.
        schema_context: Optional schema text for grounding.
        temperature: Generation temperature (default 0.3 for determinism).

    Returns:
        dict with 'insights', 'recommendations', 'summary', 'error'
    """
    df = _dataframe_to_records(data, columns)
    summary = summarize_dataframe(df)

    client = get_groq_client()
    if client.client is None:
        return {
            'insights': "Insight generation is unavailable because the Groq client is not configured.",
            'recommendations': '',
            'summary': summary,
            'error': 'Groq client not initialized.',
        }

    try:
        prompt_type = 'generate_insights'
        prompt = _build_insight_prompt(question, summary, schema_context)

        start = time.time()
        chat_completion = client.client.chat.completions.create(
            model=client.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
        )
        response_text = chat_completion.choices[0].message.content.strip()
        elapsed = int((time.time() - start) * 1000)

        client._log_call(prompt_type, prompt, response_text, None, elapsed)

        return {
            'insights': response_text,
            'recommendations': '',
            'summary': summary,
            'error': None,
        }
    except Exception as e:
        logger.error(f"Insight generation failed: {e}")
        return {
            'insights': '',
            'recommendations': '',
            'summary': summary,
            'error': str(e),
        }


def generate_recommendations(question: str, data: list, columns: list,
                             insights: str, dimension: str = None) -> dict:
    """
    Generate 2-3 actionable recommendations tied to the question's dimension.

    Args:
        question: The original user question.
        data: List of rows (lists).
        columns: Column names.
        insights: Previously generated insight text.
        dimension: The primary dimension from the question (e.g., 'region', 'product').

    Returns:
        dict with 'recommendations', 'error'
    """
    df = _dataframe_to_records(data, columns)
    summary = summarize_dataframe(df)

    client = get_groq_client()
    if client.client is None:
        return {
            'recommendations': "Recommendations unavailable - configure GROQ_API_KEY.",
            'error': 'Groq client not initialized.',
        }

    if not dimension:
        # Heuristic: extract dimension from question by looking for patterns
        q_lower = question.lower()
        common_dims = ['region', 'product', 'category', 'channel', 'segment', 'country', 'city', 'department']
        for dim in common_dims:
            if dim in q_lower:
                dimension = dim
                break
        if not dimension:
            # Try noun after preposition, fallback to first column after date
            date_cols = [c for c in columns if 'date' in c.lower() or 'time' in c.lower()]
            value_cols = [c for c in columns if c not in date_cols]
            dimension = value_cols[0] if value_cols else columns[0] if columns else 'metric'

    try:
        prompt_type = 'generate_recommendations'
        prompt = _build_recommendation_prompt(question, dimension, summary, insights)

        start = time.time()
        chat_completion = client.client.chat.completions.create(
            model=client.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        response_text = chat_completion.choices[0].message.content.strip()
        elapsed = int((time.time() - start) * 1000)

        client._log_call(prompt_type, prompt, response_text, None, elapsed)

        return {'recommendations': response_text, 'error': None}
    except Exception as e:
        logger.error(f"Recommendation generation failed: {e}")
        return {'recommendations': '', 'error': str(e)}