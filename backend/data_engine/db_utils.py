import logging
import sqlite3
from urllib.parse import urlparse

import psycopg2

logger = logging.getLogger('data_engine')

_readonly_conn = None


def _parse_db_url(url: str) -> dict:
    parsed = urlparse(url)
    return {
        'dbname': parsed.path.lstrip('/'),
        'user': parsed.username,
        'password': parsed.password,
        'host': parsed.hostname,
        'port': parsed.port or 5432,
    }


def _is_sqlite_url(url: str) -> bool:
    return (url or '').startswith('sqlite:')


def _sqlite_path_from_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.path in ('', '/:memory:'):
        return ':memory:'

    path = parsed.path
    if path.startswith('/') and len(path) > 3 and path[2] == ':':
        return path.lstrip('/')
    if parsed.netloc:
        return f'{parsed.netloc}{path}'
    if path.startswith('/') and path.count('/') == 1:
        path = path.lstrip('/')
    if not path.startswith('/') and not (len(path) > 2 and path[1] == ':'):
        try:
            from django.conf import settings
            return str(settings.BASE_DIR / path)
        except Exception:
            return path
    return path


def get_readonly_connection(database_url: str = None):
    global _readonly_conn

    if database_url is None:
        from django.conf import settings
        database_url = settings.DATABASE_URL

    if _is_sqlite_url(database_url):
        db_path = _sqlite_path_from_url(database_url)
        conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
        logger.info("Read-only SQLite database connection established.")
        return conn

    if _readonly_conn is not None and _readonly_conn.closed == 0:
        return _readonly_conn

    params = _parse_db_url(database_url)
    params['user'] = 'bi_readonly'
    params['password'] = 'changeme'

    try:
        _readonly_conn = psycopg2.connect(**params)
        _readonly_conn.set_session(readonly=True, autocommit=True)
        logger.info("Read-only PostgreSQL database connection established.")
        return _readonly_conn
    except Exception as e:
        logger.error(f"Failed to create read-only connection: {e}")
        raise


def close_readonly_connection():
    global _readonly_conn
    if _readonly_conn and _readonly_conn.closed == 0:
        _readonly_conn.close()
        logger.info("Read-only database connection closed.")
    _readonly_conn = None


def execute_readonly_query(sql: str, database_url: str = None) -> dict:
    logger.info(f"Executing read-only SQL (first 200 chars): {sql[:200]}")
    if database_url is None:
        from django.conf import settings
        database_url = settings.DATABASE_URL

    conn = None
    cur = None
    try:
        conn = get_readonly_connection(database_url)
        cur = conn.cursor()
        cur.execute(sql)

        if cur.description is None:
            return {
                'success': False,
                'columns': [],
                'rows': [],
                'row_count': 0,
                'error': 'Only SELECT queries are allowed on the read-only connection.',
            }

        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        rows_list = [list(row) for row in rows]
        logger.info(f"Query returned {len(rows_list)} rows, {len(columns)} columns.")
        return {
            'success': True,
            'columns': columns,
            'rows': rows_list,
            'row_count': len(rows_list),
            'error': None,
        }
    except Exception as e:
        logger.error(f"Read-only query failed: {e}")
        return {
            'success': False,
            'columns': [],
            'rows': [],
            'row_count': 0,
            'error': str(e),
        }
    finally:
        try:
            if cur is not None:
                cur.close()
        except Exception:
            pass

        if _is_sqlite_url(database_url) and conn is not None:
            try:
                conn.close()
            except Exception:
                pass
