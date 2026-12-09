"""Fresh publisher/gateway heartbeats; missing or stale reports remain unknown."""
from datetime import datetime, timezone

from backend.shared import db

FRESH_SQL = "h.reported_at >= now() - interval '12 seconds'"
STATE_SQL = f"CASE WHEN {FRESH_SQL} THEN h.state ELSE 'unknown' END"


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
