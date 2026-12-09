"""Advisory quota and unusual ingest alerts. Financial ledger remains authoritative."""
import os,time
from datetime import datetime, timezone
import psycopg
from psycopg.rows import dict_row
from prometheus_client import Counter,start_http_server

DSN=os.environ.get('WORKER_DATABASE_URL','')
ALERTS=Counter('operations_alerts_total','Generated operational alerts',['kind'])
ERRORS=Counter('operations_errors_total','Operational reconciliation failures')

def evaluate(conn,at=None):
    at=at or datetime.now(timezone.utc)
    day=at.date().isoformat()
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(8729148)')
        rows=conn.execute('''SELECT t.id, p.hot_included_tb,COALESCE(b.hot_bytes,0) AS hot_bytes
            FROM tenants t JOIN plans p ON (t.plan_code,t.plan_version)=(p.code,p.version)
            LEFT JOIN usage_balances b ON b.tenant_id=t.id''').fetchall()
        for row in rows:
            included=int(row['hot_included_tb']*10**12)
            ratio=row['hot_bytes']/included if included else 0
            for boundary in (80,100,120):
                if ratio*100<boundary:continue
                key=f'quota:{day}:{boundary}'
                inserted=conn.execute('''INSERT INTO alerts(tenant_id,kind,detail,event_key)
                    VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id''',
                    (row['id'],'quota_high',f'Hot storage at {ratio*100:.1f}% of included bytes',key)).fetchone()
                if inserted:ALERTS.labels('quota_high').inc()
            totals=conn.execute('''SELECT
                COALESCE(sum(hot_delta_bytes) FILTER (WHERE occurred_at >= %s::timestamptz - interval '1 day'),0) AS today,
                COALESCE(sum(hot_delta_bytes) FILTER (WHERE occurred_at >= %s::timestamptz - interval '8 day'
                   AND occurred_at < %s::timestamptz - interval '1 day'),0) AS previous
                FROM usage_events WHERE tenant_id=%s AND occurred_at >= %s::timestamptz - interval '8 day' ''',
                (at,at,at,row['id'],at)).fetchone()
            previous_daily=max(0,totals['previous']/7)
            if totals['today']>1_000_000_000 and previous_daily>0 and totals['today']>2*previous_daily:
                key=f'ingest_anomaly:{day}'
                inserted=conn.execute('''INSERT INTO alerts(tenant_id,kind,detail,event_key)
                    VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id''',
                    (row['id'],'ingest_anomaly','Daily hot storage growth exceeds twice the trailing seven-day average',key)).fetchone()
                if inserted:ALERTS.labels('ingest_anomaly').inc()

def run():
    if not DSN:raise RuntimeError('WORKER_DATABASE_URL required')
    start_http_server(9104)
    while True:
        try:
            with psycopg.connect(DSN,row_factory=dict_row) as conn:evaluate(conn)
        except (OSError,psycopg.Error) as exc:ERRORS.inc();print(f'operations: {exc}',flush=True)
        time.sleep(60)

if __name__=='__main__':run()
