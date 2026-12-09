"""Cut off route grants issued at or before revoked_at. Media reads the same row."""
from backend.shared import db
from backend.tenant.infrastructure.tenantdb.audit import record


def revoke(ctx, camera_id):
    row = db.one(ctx.connection, '''INSERT INTO route_cutoffs(tenant_id, camera_id, revoked_at)
        SELECT %s, id, now() FROM cameras
        WHERE tenant_id=%s AND id=%s AND deleted_at IS NULL
        ON CONFLICT (tenant_id, camera_id) DO UPDATE SET revoked_at=now()
        RETURNING camera_id, revoked_at''', (ctx.tenant_id, ctx.tenant_id, camera_id))
    if row:
        record(ctx, 'route.revoke', camera_id, {})
    return row
