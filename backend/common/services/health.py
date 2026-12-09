"""Fresh publisher/gateway heartbeats; missing or stale reports remain unknown."""
from datetime import datetime, timezone

from backend.common import db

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


def tenant_summary(conn, tenant_id):
    rows = db.all_rows(conn, f'''SELECT s.id AS site_id,COALESCE(s.name,'Unassigned') AS site_name,
        count(c.id) AS registered,
        count(c.id) FILTER (WHERE {FRESH_SQL} AND h.state='connected') AS online,
        count(c.id) FILTER (WHERE {FRESH_SQL} AND h.state IN ('disconnected','decoder_stalled')) AS offline,
        count(c.id) FILTER (WHERE {FRESH_SQL} AND h.state='reconnecting') AS reconnecting,
        count(c.id) FILTER (WHERE h.reported_at IS NULL OR NOT ({FRESH_SQL})) AS unknown
        FROM cameras c LEFT JOIN sites s ON s.tenant_id=c.tenant_id AND s.id=c.site_id
        LEFT JOIN camera_health h ON h.camera_id=c.id
        WHERE c.tenant_id=%s AND c.deleted_at IS NULL
        GROUP BY s.id,s.name ORDER BY s.name NULLS FIRST''', (tenant_id,))
    totals = {key: sum(row[key] for row in rows)
              for key in ('registered', 'online', 'offline', 'reconnecting', 'unknown')}
    return {'as_of': datetime.now(timezone.utc), **totals, 'sites': rows}
