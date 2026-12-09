"""TenantDB reconciliation. Runs as tenant_worker (BYPASSRLS) and writes findings."""
import os
import time
from datetime import datetime, timezone

import psycopg
from prometheus_client import Counter, start_http_server
from psycopg.rows import dict_row

from backend.workers.reconciliation.compare import compare_row

DSN = os.environ.get('WORKER_DATABASE_URL', '')
FINDINGS = Counter('reconciliation_findings_total', 'Drift rows written', ['kind'])
ERRORS = Counter('reconciliation_errors_total', 'Reconciliation loop failures')

LEDGER = '''SELECT t.id AS tenant_id,
    COALESCE((SELECT sum(hot_delta_bytes) FROM usage_events e WHERE e.tenant_id=t.id),0) AS hot_events,
    COALESCE((SELECT sum(archive_delta_bytes) FROM usage_events e WHERE e.tenant_id=t.id),0) AS archive_events,
    COALESCE(b.hot_bytes,0) AS hot_balance,
    COALESCE(b.archive_bytes,0) AS archive_balance,
    COALESCE((SELECT sum(size_bytes) FROM recordings r
              WHERE r.tenant_id=t.id AND r.state='ready'),0) AS recording_bytes
  FROM tenants t LEFT JOIN usage_balances b ON b.tenant_id=t.id
  WHERE t.status='active' '''


def reconcile(conn, on=None):
    day = (on or datetime.now(timezone.utc)).date()
    written = 0
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(8729149)')
        for row in conn.execute(LEDGER).fetchall():
            found = compare_row(row['hot_events'], row['archive_events'], row['hot_balance'],
                                row['archive_balance'], row['recording_bytes'])
            kinds = tuple(item['kind'] for item in found) or ('',)
            conn.execute('''DELETE FROM reconciliation_findings
                WHERE tenant_id=%s AND found_on=%s AND kind <> ALL(%s)''',
                         (row['tenant_id'], day, list(kinds)))
            for item in found:
                conn.execute('''INSERT INTO reconciliation_findings
                    (tenant_id, kind, expected_bytes, actual_bytes, detail, found_on)
                    VALUES (%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (tenant_id, kind, found_on) DO UPDATE
                    SET expected_bytes=EXCLUDED.expected_bytes,
                        actual_bytes=EXCLUDED.actual_bytes,
                        detail=EXCLUDED.detail, found_at=now()''',
                             (row['tenant_id'], item['kind'], item['expected_bytes'],
                              item['actual_bytes'], item['detail'], day))
                FINDINGS.labels(item['kind']).inc()
                written += 1
    return written


def run():
    if not DSN:
        raise RuntimeError('WORKER_DATABASE_URL required')
    start_http_server(9105)
    while True:
        try:
            with psycopg.connect(DSN, row_factory=dict_row) as conn:
                reconcile(conn)
        except (OSError, psycopg.Error) as exc:
            ERRORS.inc()
            print(f'reconciliation: {exc}', flush=True)
        time.sleep(60)
