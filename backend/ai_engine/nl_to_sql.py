"""
NL -> SQL engine using Google Gemini.

- Schema context is passed as structured text (no vector store / retrieval).
- Dynamic glossary built from column names in the active Dataset.
- Timezone-aware current date for relative time phrases.
- 5 few-shot Q->SQL examples.
- Response caching via QueryLog hash (last 10 minutes).
- SQL validation + bi_readonly execution with one Gemini retry on failure.
"""
import hashlib
import json
import logging
import re
import time
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.models import Dataset, QueryLog
from data_engine.db_utils import execute_readonly_query

logger = logging.getLogger('ai_engine')

# Forbidden SQL keywords / patterns
FORBIDDEN_PATTERNS = [
    r'\bdrop\b',
    r'\bdelete\b',
    r'\bupdate\b',
    r'\binsert\b',
    r'\balter\b',
    r'\battach\b',
    r'\bpragma\b',
    r'\bgrant\b',
    r'\brevoke\b',
    r'--',
    r'/\*',
]

# Common synonym map for dynamic glossary generation
SYNONYM_MAP = {
    'profit': ['earnings', 'margin', 'net income', 'net profit'],
    'sales': ['revenue', 'income', 'turnover', 'receipts'],
    'quantity': ['qty', 'units', 'count', 'volume'],
    'discount': ['rebate', 'markdown', 'reduction'],
    'customer': ['client', 'buyer', 'account'],
    'product': ['item', 'sku', 'goods'],
    'region': ['area', 'territory', 'zone', 'geo'],
    'category': ['type', 'class', 'segment'],
    'order': ['purchase', 'transaction'],
    'date': ['day', 'time', 'period'],
    'cost': ['expense', 'spend', 'outlay'],
    'price': ['amount', 'value', 'rate'],
    'name': ['title', 'label'],
    'city': ['town', 'location'],
    'state': ['province', 'region'],
    'country': ['nation'],
    'ship': ['delivery', 'shipping', 'dispatch'],
}


def _get_env(key: str, default: str = '') -> str:
    """Read env via django-environ if available, else settings/os."""
    try:
        return settings.env(key, default=default)
    except Exception:
        import os
        return os.environ.get(key, default)


def _hash_question(question: str) -> str:
    return hashlib.sha256(question.strip().lower().encode('utf-8')).hexdigest()[:64]


def _schema_to_text(schema_snapshot: dict, table_name: str) -> str:
    """Convert schema_snapshot JSON into structured text for the prompt."""
    lines = [f"Table: {table_name}"]
    columns = schema_snapshot.get('columns', [])
    dtypes = schema_snapshot.get('dtypes', {})
    samples = schema_snapshot.get('samples', {})

    if not columns and isinstance(schema_snapshot, dict):
        # Support alternate shape: {col: {"dtype":..., "samples":[...]}}
        for col, meta in schema_snapshot.items():
            if col in ('columns', 'dtypes', 'samples', 'row_count', 'column_count'):
                continue
            if isinstance(meta, dict):
                dtype = meta.get('dtype', 'unknown')
                samp = meta.get('samples', [])
                line = f"  - {col} ({dtype})"
                if samp:
                    line += f" samples={samp[:3]}"
                lines.append(line)
        return "\n".join(lines)

    for col in columns:
        dtype = dtypes.get(col, 'unknown')
        samp = samples.get(col, [])
        line = f"  - {col} ({dtype})"
        if samp:
            line += f" samples={samp[:3]}"
        lines.append(line)

    row_count = schema_snapshot.get('row_count')
    if row_count is not None:
        lines.append(f"Row count: {row_count}")
    return "\n".join(lines)


def build_glossary(schema_snapshot: dict) -> str:
    """
    Build a glossary block dynamically from column names in the current dataset.
    Maps common synonyms to actual column names when present.
    """
    columns = schema_snapshot.get('columns', [])
    if not columns and isinstance(schema_snapshot, dict):
        columns = [
            k for k, v in schema_snapshot.items()
            if isinstance(v, dict) and k not in ('columns', 'dtypes', 'samples', 'row_count', 'column_count')
        ]

    col_lower = {c.lower(): c for c in columns}
    glossary_lines = []

    for key, synonyms in SYNONYM_MAP.items():
        # Match if column name contains the key or equals it
        matched_cols = [orig for low, orig in col_lower.items() if key in low]
        if matched_cols:
            col = matched_cols[0]
            syn_str = ", ".join(f'"{s}"' for s in synonyms)
            glossary_lines.append(f'  - {syn_str} -> column "{col}"')

    # Also map exact column names to themselves for clarity
    for col in columns:
        glossary_lines.append(f'  - "{col}" -> column "{col}"')

    if not glossary_lines:
        return "No glossary available."
    return "Business term glossary (use these column mappings):\n" + "\n".join(glossary_lines)


def _few_shot_examples(table_name: str, columns: list) -> str:
    """
    5 few-shot Q->SQL pairs:
    top-N, max aggregation, month filtering, GROUP BY + ORDER BY, month-over-month.
    Uses real column names when available, otherwise generic placeholders.
    """
    # Heuristic column picks
    def pick(*candidates, default='col1'):
        for c in candidates:
            for col in columns:
                if c in col.lower():
                    return col
        return columns[0] if columns else default

    sales = pick('sales', 'revenue', 'amount', 'total')
    profit = pick('profit', 'margin', 'earnings')
    category = pick('category', 'segment', 'type', 'region')
    date_col = pick('date', 'order_date', 'ship_date', 'created')
    product = pick('product', 'item', 'name')

    examples = f"""
Example 1 — Top-N:
Q: What are the top 5 {product}s by {sales}?
SQL: SELECT "{product}", SUM("{sales}") AS total_sales FROM "{table_name}" GROUP BY "{product}" ORDER BY total_sales DESC LIMIT 5;

Example 2 — Max aggregation:
Q: What is the maximum {profit}?
SQL: SELECT MAX("{profit}") AS max_profit FROM "{table_name}";

Example 3 — Month filtering:
Q: Show {sales} for January 2024.
SQL: SELECT * FROM "{table_name}" WHERE strftime('%Y', "{date_col}") = '2024' AND strftime('%m', "{date_col}") = '01';

Example 4 — GROUP BY + ORDER BY:
Q: Total {sales} by {category}, highest first.
SQL: SELECT "{category}", SUM("{sales}") AS total_sales FROM "{table_name}" GROUP BY "{category}" ORDER BY total_sales DESC;

Example 5 — Month-over-month comparison:
Q: Compare monthly {sales} month over month.
SQL: SELECT strftime('%Y-%m', "{date_col}") AS month, SUM("{sales}") AS total_sales, LAG(SUM("{sales}")) OVER (ORDER BY strftime('%Y-%m', "{date_col}")) AS prev_month_sales FROM "{table_name}" GROUP BY strftime('%Y-%m', "{date_col}") ORDER BY month;
""".strip()
    return examples


def build_prompt(question: str, schema_text: str, glossary: str, table_name: str, columns: list) -> str:
    """Build the full NL->SQL prompt with schema, glossary, date, and few-shots."""
    now = timezone.now()
    current_date = now.strftime('%Y-%m-%d')
    current_tz = str(now.tzinfo) if now.tzinfo else 'UTC'

    few_shots = _few_shot_examples(table_name, columns)

    prompt = f"""You are an expert SQLite SQL generator for a business intelligence system.

Current date (timezone-aware): {current_date} ({current_tz})
Use this date when interpreting relative time phrases like "last month", "this year", "yesterday", "last quarter".

Database Schema:
{schema_text}

{glossary}

IMPORTANT RULES:
1. Output ONLY a single SQLite SELECT (or WITH ... SELECT) query.
2. No explanations, no markdown, no code fences.
3. Use only tables and columns from the schema above.
4. Prefer double-quoted identifiers for table/column names.
5. Read-only only — never write/modify data.
6. If the question cannot be answered, output: -- UNABLE: <reason>

Few-shot examples:
{few_shots}

Natural language question:
{question}

SQL:"""
    return prompt


def strip_sql_fences(text: str) -> str:
    """Strip ```sql / ``` fences unconditionally."""
    if not text:
        return ''
    text = text.strip()
    # Remove opening fence
    text = re.sub(r'^```(?:sql|SQL|postgresql|postgres)?\s*\n?', '', text)
    # Remove closing fence
    text = re.sub(r'\n?```\s*$', '', text)
    return text.strip()


def validate_sql(sql: str) -> tuple:
    """
    Validate SQL for safety.
    Rejects: drop, delete, update, insert, alter, attach, pragma, grant, revoke, --, /*, multiple ;
    Requires starts with SELECT or WITH.
    Returns (is_valid: bool, error: str|None)
    """
    if not sql or not sql.strip():
        return False, 'Empty SQL.'

    cleaned = sql.strip()
    upper = cleaned.upper()

    # Must start with SELECT or WITH
    if not (upper.startswith('SELECT') or upper.startswith('WITH')):
        return False, 'SQL must start with SELECT or WITH.'

    # Multiple statements (more than one semicolon that is not trailing)
    body = cleaned.rstrip(';').strip()
    if ';' in body:
        return False, 'Multiple SQL statements are not allowed.'

    # Forbidden patterns
    lower = cleaned.lower()
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, lower, re.IGNORECASE):
            return False, f'Forbidden SQL pattern detected: {pattern}'

    return True, None


def get_cached_query(question: str, minutes: int = 10) -> QueryLog | None:
    """Return a successful QueryLog match for the same question hash within the last N minutes."""
    qhash = _hash_question(question)
    cutoff = timezone.now() - timedelta(minutes=minutes)
    return (
        QueryLog.objects
        .filter(
            question_hash=qhash,
            status='completed',
            sql_generated__isnull=False,
            created_at__gte=cutoff,
        )
        .exclude(sql_generated='')
        .order_by('-created_at')
        .first()
    )


def _call_groq(prompt: str, max_retries: int = 3) -> str:
    """
    Call Groq with temperature=0.
    Retries up to max_retries times with exponential backoff on 429 errors.
    """
    api_key = _get_env('GROQ_API_KEY', '')
    model_name = _get_env('GROQ_MODEL', 'llama-3.3-70b-versatile')

    if not api_key:
        logger.warning('GROQ_API_KEY not set — returning mock SQL.')
        return "SELECT 1 AS mock_result;"

    from groq import Groq
    client = Groq(api_key=api_key)

    for attempt in range(1, max_retries + 1):
        try:
            chat_completion = client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=model_name,
                temperature=0
            )
            text = chat_completion.choices[0].message.content
            if not text:
                logger.warning('Groq response has no text.')
                return '-- UNABLE: Model returned no text.'
            return text.strip()

        except Exception as e:
            err_str = str(e)
            if '429' in err_str or 'rate limit' in err_str.lower():
                if attempt < max_retries:
                    wait = 15 * attempt  # 15s, 30s
                    logger.warning(f'Groq 429 rate limit — retrying in {wait}s (attempt {attempt}/{max_retries})')
                    time.sleep(wait)
                    continue
                raise RuntimeError(
                    'Groq API quota exceeded. Free tier limit reached. '
                    'Please wait a moment and try again.'
                )
            if '403' in err_str or 'PERMISSION_DENIED' in err_str:
                raise RuntimeError(
                    'Groq API access denied (403). Check your API key.'
                )
            logger.error(f'Groq API call failed: {e}')
            raise


def generate_sql(question: str, dataset: Dataset = None, schema_context: str = None) -> dict:
    """
    Generate SQL from a natural-language question.

    Args:
        question: Natural language question.
        dataset: Active Dataset (preferred — uses schema_snapshot).
        schema_context: Optional pre-built schema text override.

    Returns:
        {
            'sql': str,
            'error': str|None,
            'cached': bool,
            'query_log_id': int|None,
            'prompt_preview': str,
        }
    """
    start = time.time()
    question = (question or '').strip()
    if not question:
        return {'sql': '', 'error': 'No question provided.', 'cached': False, 'query_log_id': None}

    # Cache check
    cached = get_cached_query(question, minutes=10)
    if cached:
        logger.info(f'Cache hit for question_hash={cached.question_hash}')
        return {
            'sql': cached.sql_generated,
            'error': None,
            'cached': True,
            'query_log_id': cached.id,
            'result_json': cached.result_json,
        }

    # Resolve schema
    table_name = 'data'
    columns = []
    schema_snapshot = {}

    if dataset is not None:
        table_name = dataset.table_name or 'data'
        schema_snapshot = dataset.schema_snapshot or {}
        columns = schema_snapshot.get('columns', [])
        if not columns and isinstance(schema_snapshot, dict):
            columns = [
                k for k, v in schema_snapshot.items()
                if isinstance(v, dict) and k not in ('columns', 'dtypes', 'samples', 'row_count', 'column_count')
            ]
        schema_text = schema_context or _schema_to_text(schema_snapshot, table_name)
    else:
        schema_text = schema_context or 'No schema available.'
        schema_snapshot = {}

    glossary = build_glossary(schema_snapshot)
    prompt = build_prompt(question, schema_text, glossary, table_name, columns)

    logger.info(f'Generating SQL for: {question[:120]}')
    logger.debug(f'Prompt preview: {prompt[:500]}')

    try:
        raw = _call_groq(prompt)
    except Exception as e:
        qhash = _hash_question(question)
        log = QueryLog.objects.create(
            question=question,
            question_hash=qhash,
            sql_generated='',
            error_message=str(e),
            status='failed',
        )
        return {
            'sql': '',
            'error': str(e),
            'cached': False,
            'query_log_id': log.id,
        }

    sql = strip_sql_fences(raw)

    if sql.startswith('-- UNABLE:'):
        reason = sql.replace('-- UNABLE:', '').strip()
        qhash = _hash_question(question)
        log = QueryLog.objects.create(
            question=question,
            question_hash=qhash,
            sql_generated='',
            error_message=reason,
            status='failed',
        )
        return {
            'sql': '',
            'error': reason,
            'cached': False,
            'query_log_id': log.id,
        }

    valid, val_err = validate_sql(sql)
    if not valid:
        qhash = _hash_question(question)
        log = QueryLog.objects.create(
            question=question,
            question_hash=qhash,
            sql_generated=sql,
            error_message=val_err,
            status='failed',
        )
        logger.warning(f'SQL validation failed: {val_err}')
        return {
            'sql': sql,
            'error': val_err,
            'cached': False,
            'query_log_id': log.id,
        }

    elapsed = int((time.time() - start) * 1000)
    qhash = _hash_question(question)
    log = QueryLog.objects.create(
        question=question,
        question_hash=qhash,
        sql_generated=sql,
        status='pending',
        insight_text=json.dumps({'elapsed_ms': elapsed, 'table': table_name}),
    )

    logger.info(f'SQL generated in {elapsed}ms: {sql[:200]}')
    return {
        'sql': sql,
        'error': None,
        'cached': False,
        'query_log_id': log.id,
        'prompt_preview': prompt[:500],
    }


def execute_sql_with_retry(sql: str, question: str = '', schema_context: str = '',
                           query_log_id: int = None) -> dict:
    """
    Execute SQL via bi_readonly connection.
    On failure, one retry: feed error back to Gemini to fix the SQL.
    Fail cleanly if still broken.
    """
    logger.info(f'Executing SQL (first 200 chars): {sql[:200]}')

    # Validate first
    valid, val_err = validate_sql(sql)
    if not valid:
        return {
            'success': False,
            'columns': [],
            'rows': [],
            'row_count': 0,
            'error': val_err,
            'sql': sql,
            'retried': False,
        }

    result = execute_readonly_query(sql)

    if result.get('success'):
        # Update QueryLog
        if query_log_id:
            try:
                log = QueryLog.objects.get(pk=query_log_id)
                log.result_json = json.dumps(result, default=str)
                log.status = 'completed'
                log.error_message = ''
                log.save()
            except QueryLog.DoesNotExist:
                pass
        return {**result, 'sql': sql, 'retried': False}

    # --- Retry once with error feedback ---
    error_msg = result.get('error', 'Unknown SQL error')
    logger.warning(f'SQL execution failed, attempting Gemini retry: {error_msg}')

    retry_prompt = f"""The following PostgreSQL SELECT query failed with an error.
Fix the query so it runs correctly. Output ONLY the corrected SQL — no explanations, no markdown.

Schema / context:
{schema_context or 'Not provided.'}

Original question:
{question or 'Not provided.'}

Failed SQL:
{sql}

Error:
{error_msg}

Corrected SQL:"""

    try:
        raw_fixed = _call_groq(retry_prompt)
        fixed_sql = strip_sql_fences(raw_fixed)

        valid2, val_err2 = validate_sql(fixed_sql)
        if not valid2:
            logger.error(f'Retry SQL also failed validation: {val_err2}')
            if query_log_id:
                try:
                    log = QueryLog.objects.get(pk=query_log_id)
                    log.error_message = f'Original: {error_msg}; Retry validation: {val_err2}'
                    log.status = 'failed'
                    log.save()
                except QueryLog.DoesNotExist:
                    pass
            return {
                'success': False,
                'columns': [],
                'rows': [],
                'row_count': 0,
                'error': f'Original error: {error_msg}. Retry validation failed: {val_err2}',
                'sql': sql,
                'retry_sql': fixed_sql,
                'retried': True,
            }

        retry_result = execute_readonly_query(fixed_sql)
        if retry_result.get('success'):
            logger.info('Retry SQL succeeded.')
            if query_log_id:
                try:
                    log = QueryLog.objects.get(pk=query_log_id)
                    log.sql_generated = fixed_sql
                    log.result_json = json.dumps(retry_result, default=str)
                    log.status = 'completed'
                    log.error_message = ''
                    log.save()
                except QueryLog.DoesNotExist:
                    pass
            return {**retry_result, 'sql': fixed_sql, 'original_sql': sql, 'retried': True}

        # Still failed
        final_err = retry_result.get('error', 'Unknown error on retry')
        logger.error(f'Retry SQL also failed: {final_err}')
        if query_log_id:
            try:
                log = QueryLog.objects.get(pk=query_log_id)
                log.error_message = f'Original: {error_msg}; Retry: {final_err}'
                log.status = 'failed'
                log.save()
            except QueryLog.DoesNotExist:
                pass
        return {
            'success': False,
            'columns': [],
            'rows': [],
            'row_count': 0,
            'error': f'Original error: {error_msg}. Retry error: {final_err}',
            'sql': sql,
            'retry_sql': fixed_sql,
            'retried': True,
        }

    except Exception as e:
        logger.error(f'Retry generation failed: {e}')
        if query_log_id:
            try:
                log = QueryLog.objects.get(pk=query_log_id)
                log.error_message = f'Original: {error_msg}; Retry exception: {e}'
                log.status = 'failed'
                log.save()
            except QueryLog.DoesNotExist:
                pass
        return {
            'success': False,
            'columns': [],
            'rows': [],
            'row_count': 0,
            'error': f'Original error: {error_msg}. Retry failed: {e}',
            'sql': sql,
            'retried': True,
        }


def ask_and_execute(question: str, dataset: Dataset = None, schema_context: str = None) -> dict:
    """
    End-to-end: generate SQL (with cache) then execute with retry.
    """
    gen = generate_sql(question, dataset=dataset, schema_context=schema_context)
    if gen.get('error') and not gen.get('sql'):
        return gen

    # If cached and has results, return them
    if gen.get('cached') and gen.get('result_json'):
        try:
            exec_result = json.loads(gen['result_json'])
            return {
                **gen,
                'execution_result': exec_result,
            }
        except (json.JSONDecodeError, TypeError):
            pass

    sql = gen.get('sql', '')
    if not sql:
        return gen

    # Build schema text for retry context
    if dataset is not None and not schema_context:
        schema_context = _schema_to_text(dataset.schema_snapshot or {}, dataset.table_name)

    exec_result = execute_sql_with_retry(
        sql,
        question=question,
        schema_context=schema_context or '',
        query_log_id=gen.get('query_log_id'),
    )

    return {
        **gen,
        'sql': exec_result.get('sql', sql),
        'execution_result': exec_result,
        'error': exec_result.get('error') if not exec_result.get('success') else gen.get('error'),
    }