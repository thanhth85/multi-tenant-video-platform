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
    if not DATABASE_URL or not SECRET:raise RuntimeError('Missing report projection configuration')
    from backend.shared.config import settings
    settings.validate('report-projection')
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn, httpx.Client() as client:
        while True:
            try:
                refresh_rollups(conn,client)
            except (psycopg.Error,httpx.HTTPError,KeyError,ValueError) as exc:
                print(f'report projection retry: {type(exc).__name__}',flush=True)
                conn.rollback()
            time.sleep(30)

if __name__=='__main__':main()
