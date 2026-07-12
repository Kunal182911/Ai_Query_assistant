"""
Groq AI client for the AI Business Intelligence Assistant.

Generates SQL from natural-language queries, answers questions about data,
and provides insight recommendations. All calls log input/output/errors.
No vector store or retrieval layer is used — schema context is passed
directly as structured text in the prompt.
"""
import logging
import time
import json
import os
from django.conf import settings

logger = logging.getLogger('ai_engine')


class GroqClient:
    """Client for interacting with Groq's API."""

    def __init__(self):
        try:
            self.api_key = settings.env('GROQ_API_KEY', default='')
            self.model_name = settings.env('GROQ_MODEL', default='llama-3.3-70b-versatile')
        except AttributeError:
            self.api_key = os.environ.get('GROQ_API_KEY', '')
            self.model_name = os.environ.get('GROQ_MODEL', 'llama-3.3-70b-versatile')
        
        if not self.api_key:
            logger.warning("GROQ_API_KEY not set — AI engine will use mock responses.")
            self.client = None
        else:
            try:
                from groq import Groq
                self.client = Groq(api_key=self.api_key)
            except ImportError:
                logger.warning("groq not installed — AI engine will use mock responses.")
                self.client = None

    def _log_call(self, prompt_type: str, prompt: str, response: str, error: str = None, elapsed_ms: int = 0):
        """Log every AI engine call with input/output/errors."""
        log_entry = {
            'type': prompt_type,
            'prompt_preview': prompt[:500],
            'response_preview': response[:500] if response else '',
            'error': error,
            'elapsed_ms': elapsed_ms,
        }
        logger.info(f"Groq API call: {json.dumps(log_entry)}")

    def generate_sql(self, natural_query: str, schema_context: str) -> dict:
        """
        Generate a PostgreSQL SELECT query from a natural-language question.

        Args:
            natural_query: The user's question in natural language.
            schema_context: Structured text describing the database schema.

        Returns:
            dict with keys: 'sql' (str), 'error' (str|None), 'response_text' (str)
        """
        prompt = f"""You are an AI SQL generator for a business intelligence system.
Given the following database schema and a natural-language question, generate a SQLite SELECT query that answers the question.

IMPORTANT RULES:
1. Output ONLY the SQL query — no explanations, no markdown, no code fences.
2. The query MUST be a SELECT statement (read-only).
3. Use only the tables and columns described in the schema.
4. If the question cannot be answered with the available schema, output: -- UNABLE: <reason>
5. Use proper SQLite syntax (e.g., strftime for date parts).

Database Schema:
{schema_context}

Natural Language Question:
{natural_query}

SQL:"""

        start = time.time()
        try:
            if self.client is None:
                # Mock response for development
                response_text = "SELECT * FROM information_schema.tables WHERE table_schema = 'public';"
                error = None
            else:
                chat_completion = self.client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}],
                    model=self.model_name,
                    temperature=0
                )
                response_text = chat_completion.choices[0].message.content.strip()
                error = None
        except Exception as e:
            logger.error(f"Groq SQL generation failed: {e}")
            response_text = ""
            error = str(e)

        elapsed = int((time.time() - start) * 1000)
        self._log_call('generate_sql', prompt, response_text, error, elapsed)

        # Parse response
        if response_text.startswith('-- UNABLE:'):
            reason = response_text.replace('-- UNABLE:', '').strip()
            return {'sql': '', 'error': reason, 'response_text': response_text}

        # Strip markdown code fences if present
        if response_text.startswith('```'):
            lines = response_text.split('\n')
            cleaned = []
            in_fence = False
            for line in lines:
                if line.startswith('```'):
                    in_fence = not in_fence
                    continue
                if not in_fence:
                    cleaned.append(line)
            response_text = '\n'.join(cleaned).strip()

        return {'sql': response_text, 'error': error, 'response_text': response_text}

    def answer_question(self, question: str, context: str, sql_result: str = None) -> dict:
        """
        Answer a natural-language question about data, optionally with SQL results.

        Args:
            question: The user's question.
            context: Schema context or dataset description.
            sql_result: JSON string of SQL query results (optional).

        Returns:
            dict with keys: 'answer' (str), 'error' (str|None)
        """
        data_section = ""
        if sql_result:
            data_section = f"\nQuery Results:\n{sql_result}"

        prompt = f"""You are an AI business intelligence assistant.
Answer the following question based on the provided database schema and query results.

Database Schema / Context:
{context}{data_section}

Question: {question}

Provide a clear, concise answer in plain English. Include specific numbers and insights from the data where available. If the data is insufficient to answer, say so."""

        start = time.time()
        try:
            if self.client is None:
                response_text = "This is a mock response. Configure GROQ_API_KEY for real AI responses."
                error = None
            else:
                chat_completion = self.client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}],
                    model=self.model_name,
                    temperature=0
                )
                response_text = chat_completion.choices[0].message.content
                error = None
        except Exception as e:
            logger.error(f"Groq answer generation failed: {e}")
            response_text = ""
            error = str(e)

        elapsed = int((time.time() - start) * 1000)
        self._log_call('answer_question', prompt, response_text, error, elapsed)
        return {'answer': response_text, 'error': error}

    def generate_insights(self, schema_context: str, data_summary: str = None) -> dict:
        """
        Generate business insight recommendations based on available data.

        Args:
            schema_context: Structured text describing the database schema.
            data_summary: Optional summary statistics about the data.

        Returns:
            dict with keys: 'insights' (str), 'error' (str|None)
        """
        summary_section = f"\nData Summary:\n{data_summary}" if data_summary else ""
        prompt = f"""You are an AI business intelligence assistant.
Based on the available database schema and data, suggest actionable business insights, trends to investigate, and recommendations for further analysis.

Database Schema:
{schema_context}{summary_section}

Provide 3-5 specific, actionable insights. For each insight, explain what data supports it and what business decision it could inform."""

        start = time.time()
        try:
            if self.client is None:
                response_text = "Mock insights: Configure GROQ_API_KEY for real AI-generated insights."
                error = None
            else:
                chat_completion = self.client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}],
                    model=self.model_name,
                    temperature=0
                )
                response_text = chat_completion.choices[0].message.content
                error = None
        except Exception as e:
            logger.error(f"Groq insight generation failed: {e}")
            response_text = ""
            error = str(e)

        elapsed = int((time.time() - start) * 1000)
        self._log_call('generate_insights', prompt, response_text, error, elapsed)
        return {'insights': response_text, 'error': error}


# Singleton instance
_groq_client = None


def get_groq_client() -> GroqClient:
    """Get or create the singleton GroqClient instance."""
    global _groq_client
    if _groq_client is None:
        _groq_client = GroqClient()
    return _groq_client
