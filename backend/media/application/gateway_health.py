"""Fresh publisher/gateway heartbeats; missing or stale reports remain unknown."""
from datetime import datetime, timezone

from backend.shared import db

FRESH_SQL = "h.reported_at >= now() - interval '12 seconds'"
STATE_SQL = f"CASE WHEN {FRESH_SQL} THEN h.state ELSE 'unknown' END"


def record(conn, tenant_id, camera_id, state, detail):
    previous = db.one(conn, '''SELECT state FROM camera_health
        WHERE tenant_id=%s AND camera_id=%s FOR UPDATE''', (tenant_id, camera_id))
    conn.execute('''INSERT INTO camera_health(tenant_id,camera_id,state,detail,reported_at)
        VALUES(%s,%s,%s,%s,now()) ON CONFLICT(camera_id) DO UPDATE SET
        state=EXCLUDED.state,detail=EXCLUDED.detail,reported_at=EXCLUDED.reported_at''',
        (tenant_id, camera_id, state, detail))
    if previous and previous['state'] == state:
        return
    conn.execute('''INSERT INTO camera_events(tenant_id,camera_id,status,detail)
        VALUES(%s,%s,%s,%s)''', (tenant_id, camera_id, state, detail))
    if state in ('disconnected', 'decoder_stalled'):
        conn.execute('''INSERT INTO alerts(tenant_id,camera_id,kind,detail)
            VALUES(%s,%s,%s,%s)''', (tenant_id, camera_id, state, detail))


