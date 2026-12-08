"""Lease-based pilot placement. Node ownership is recorded in PostgreSQL."""
import json, os, time
from collections import Counter
from urllib.request import urlopen
import psycopg
from psycopg.rows import dict_row
from prometheus_client import Gauge, Counter, start_http_server

NODES=json.loads(os.environ.get('MEDIA_NODES','[]'))
DSN=os.environ.get('WORKER_DATABASE_URL','')
INTERVAL=int(os.environ.get('CONTROLLER_INTERVAL','10'))
ASSIGNED=Gauge('controller_assigned_cameras','Active assignments')
ERRORS=Counter('controller_errors_total','Placement errors')

def available(node):
    try:
        with urlopen(node['health_url'],timeout=2) as response:return response.status==200
    except (OSError,TimeoutError):return False

def choose(camera_id,nodes,loads):
    """Choose least saturated node with deterministic tie-break and capacity guard."""
    candidates=[n for n in nodes if loads[n['id']]<n['capacity']]
    if not candidates:return None
    return min(candidates,key=lambda n:(loads[n['id']]/n['capacity'],n['id']))['id']

def reconcile(conn,nodes):
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(8729147)')
        for n in nodes:
            conn.execute('''INSERT INTO media_nodes(id,webrtc_base,capacity,active,last_seen)
                VALUES(%s,%s,%s,%s,now()) ON CONFLICT(id) DO UPDATE SET
                webrtc_base=EXCLUDED.webrtc_base,capacity=EXCLUDED.capacity,
                active=EXCLUDED.active,last_seen=now()''',
                (n['id'],n['webrtc_base'],n['capacity'],n['active']))
        healthy=[n for n in nodes if n['active']]
        cameras=conn.execute('SELECT id,tenant_id FROM cameras WHERE deleted_at IS NULL ORDER BY id').fetchall()
        existing={r['camera_id']:r for r in conn.execute('SELECT camera_id,node_id,epoch FROM camera_assignments').fetchall()}
        loads=Counter()
        for c in cameras:
            assigned=existing.get(c['id'])
            if assigned and any(n['id']==assigned['node_id'] for n in healthy):loads[assigned['node_id']]+=1
        for c in cameras:
            assigned=existing.get(c['id'])
            node=(assigned['node_id'] if assigned and any(n['id']==assigned['node_id'] for n in healthy)
                  else choose(c['id'],healthy,loads))
            if not node:continue
            if not assigned or assigned['node_id']!=node:loads[node]+=1
            conn.execute('''INSERT INTO camera_assignments(tenant_id,camera_id,node_id,epoch,lease_until)
                VALUES(%s,%s,%s,1,now()+interval '30 seconds')
                ON CONFLICT(camera_id) DO UPDATE SET node_id=EXCLUDED.node_id,
                epoch=CASE WHEN camera_assignments.node_id=EXCLUDED.node_id
                    THEN camera_assignments.epoch ELSE camera_assignments.epoch+1 END,
                lease_until=EXCLUDED.lease_until,updated_at=now()''',(c['tenant_id'],c['id'],node))
        conn.execute('DELETE FROM camera_assignments WHERE camera_id NOT IN (SELECT id FROM cameras WHERE deleted_at IS NULL)')
        ASSIGNED.set(conn.execute('''SELECT count(*) FROM camera_assignments
            WHERE lease_until>now()''').fetchone()['count'])

def run():
    if not NODES:raise RuntimeError('MEDIA_NODES required')
    if not DSN:raise RuntimeError('WORKER_DATABASE_URL required')
    start_http_server(9102)
    while True:
        try:
            nodes=[dict(n,active=available(n)) for n in NODES]
            with psycopg.connect(DSN,row_factory=dict_row) as conn:reconcile(conn,nodes)
        except (psycopg.Error,OSError) as exc:ERRORS.inc();print(f'controller: {exc}',flush=True)
        time.sleep(INTERVAL)

if __name__=='__main__':run()
