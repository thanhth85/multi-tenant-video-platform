"""At-least-once CommonDB outbox dispatcher and read-only TenantDB rollup poller.

No process opens both databases. Private HTTP acknowledgements are idempotent.
"""
import os
import time
import httpx
import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get('DATABASE_URL', '')
PROVISION_URL = os.environ.get('TENANT_PROVISION_URL', 'http://tenant-provisioner:8000')
SECRET = os.environ.get('PROVISION_SECRET', '')


def claim(conn):
    with conn.transaction():
        row = conn.execute('''SELECT o.id,o.operation_id,o.kind,o.payload,o.attempts
          FROM platform_outbox o WHERE o.delivered_at IS NULL AND o.next_attempt_at<=now()
          AND (o.lease_until IS NULL OR o.lease_until<now())
          ORDER BY o.created_at,o.id FOR UPDATE SKIP LOCKED LIMIT 1''').fetchone()
        if row:
            conn.execute('''UPDATE platform_outbox SET lease_until=now()+interval '30 seconds',
                attempts=attempts+1 WHERE id=%s''', (row['id'],))
        return row


def acknowledge(conn, row):
    with conn.transaction():
        conn.execute('''UPDATE platform_outbox SET delivered_at=now(),lease_until=NULL,last_error=NULL
            WHERE id=%s''', (row['id'],))
        if row['kind']=='site.provision':
            conn.execute('''INSERT INTO platform_outbox(operation_id,kind,payload)
                VALUES(%s,'site.activate',%s)''', (row['operation_id'], row['payload']))
        else:
            p=row['payload']
            conn.execute("UPDATE sites SET status='active' WHERE id=%s", (p['site_id'],))
            conn.execute("UPDATE tenants SET status='active' WHERE id=%s AND status='provisioning'",
                         (p['tenant_id'],))
            conn.execute('''UPDATE platform_operations SET status='active',last_error=NULL,
              attempts=%s,updated_at=now() WHERE id=%s''', (row['attempts']+1,row['operation_id']))

def fail(conn, row, error):
    attempts=row['attempts']+1
    with conn.transaction():
        conn.execute('''UPDATE platform_outbox SET lease_until=NULL,last_error=%s,
          next_attempt_at=now()+(least(60, power(2, least(%s,6)))::integer * interval '1 second')
          WHERE id=%s''', (error[:200],attempts,row['id']))
        conn.execute('''UPDATE platform_operations SET status=CASE WHEN %s>=10 THEN 'failed'
          ELSE 'provisioning' END,attempts=%s,last_error=%s,updated_at=now()
          WHERE id=%s''', (attempts,attempts,error[:200],row['operation_id']))

def dispatch_once(conn, client):
    row=claim(conn)
    if not row:return False
    try:
        response=client.post(PROVISION_URL+'/internal/provision',
            headers={'X-Provision-Secret':SECRET},
            json={'event_id':str(row['id']),'kind':row['kind'],'payload':row['payload']},
            timeout=8)
        response.raise_for_status()
    except (httpx.HTTPError, ValueError) as exc:
        fail(conn,row,f'{type(exc).__name__}: {str(exc)[:120]}')
    else:
        acknowledge(conn,row)
    return True

def refresh_rollups(conn, client):
    response=client.get(PROVISION_URL+'/internal/report-rollups',
        headers={'X-Provision-Secret':SECRET},timeout=20)
    response.raise_for_status()
    rows=response.json()['rows']
    with conn.transaction():
        for row in rows:
            conn.execute('''INSERT INTO tenant_report_rollups(tenant_id,registered,online,offline,
              reconnecting,unknown,measured_at) VALUES(%s,%s,%s,%s,%s,%s,%s)
              ON CONFLICT (tenant_id) DO UPDATE SET registered=excluded.registered,
              online=excluded.online,offline=excluded.offline,reconnecting=excluded.reconnecting,
              unknown=excluded.unknown,measured_at=excluded.measured_at''',
              (row['tenant_id'],row['registered'],row['online'],row['offline'],
               row['reconnecting'],row['unknown'],row['measured_at']))

def main():
    if not DATABASE_URL or not SECRET:raise RuntimeError('Missing dispatcher configuration')
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn, httpx.Client() as client:
        last_report=0.0
        while True:
            try:
                active=dispatch_once(conn,client)
                if time.monotonic()-last_report>30:
                    refresh_rollups(conn,client)
                    last_report=time.monotonic()
                if not active:time.sleep(1)
            except (psycopg.Error,httpx.HTTPError,KeyError,ValueError) as exc:
                print(f'dispatcher retry: {type(exc).__name__}',flush=True)
                conn.rollback()
                time.sleep(5)

if __name__=='__main__':main()
