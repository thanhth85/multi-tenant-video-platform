"""Transaction-scoped tenant context for PostgreSQL row security."""
from contextlib import contextmanager
from uuid import UUID
import os
import threading

from . import settings

_pools = {}
_pool_lock = threading.Lock()


def pool(kind='write'):
    if kind not in ('write','read','ledger'):
        raise ValueError('Unknown database role')
    with _pool_lock:
        if kind not in _pools:
            from psycopg_pool import ConnectionPool
            url={'write':settings.DATABASE_URL,'read':settings.DATABASE_READ_URL,
                 'ledger':settings.DATABASE_LEDGER_URL}[kind]
            if not url:raise RuntimeError('DATABASE_URL is required')
            _pools[kind] = ConnectionPool(url, min_size=1,
                max_size=int(os.environ.get(f'DB_{kind.upper()}_POOL_MAX','10')),
                kwargs={'autocommit': True}, open=True)
    return _pools[kind]

def close_pools():
    with _pool_lock:
        for item in _pools.values():item.close()
        _pools.clear()


@contextmanager
def transaction(subject=None, tenant_id=None, kind='write'):
    """SET LOCAL never escapes the transaction, even after an exception."""
    with pool(kind).connection() as connection:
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
