"""Per-process PostgreSQL pool and transaction-local authorization context."""
from contextlib import contextmanager
from uuid import UUID
import os
import threading

from backend.shared.config import settings

_pools = {}
_pool_lock = threading.Lock()


def pool():
    with _pool_lock:
        if 'default' not in _pools:
            from psycopg_pool import ConnectionPool
            if not settings.DATABASE_URL:raise RuntimeError('DATABASE_URL is required')
            _pools['default'] = ConnectionPool(settings.DATABASE_URL, min_size=1,
                max_size=int(os.environ.get('DB_POOL_MAX','10')),
                kwargs={'autocommit': True}, open=True)
        return _pools['default']

def close_pools():
    with _pool_lock:
        for item in _pools.values():item.close()
        _pools.clear()


@contextmanager
def transaction(subject=None, tenant_id=None):
    """SET LOCAL never escapes the transaction, even after an exception."""
    with pool().connection() as connection:
        with connection.transaction():
            if subject is not None:
                connection.execute('SELECT set_config(%s,%s,true)', ('app.subject', subject))
            if tenant_id is not None:
                connection.execute('SELECT set_config(%s,%s,true)', ('app.tenant_id', str(UUID(str(tenant_id)))))
            yield connection


def one(connection, query, args=()):
    from psycopg.rows import dict_row
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, args)
        return cursor.fetchone()


def all_rows(connection, query, args=()):
    from psycopg.rows import dict_row
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, args)
        return cursor.fetchall()
