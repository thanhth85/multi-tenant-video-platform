"""Issue a bounded WHEP grant after tenant and camera authorization."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from backend.common import db, routes
from backend.common.ephemeral import rate_limit
from backend.common.security import TenantContext, tenant_context, require_role

router=APIRouter()

@router.get('/api/tenants/{tenant_id}/cameras/{camera_id}/route')
def route(camera_id:UUID,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'viewer','operator','manager')
    rate_limit(ctx.tenant_id,ctx.subject,'route')
    camera=db.one(ctx.connection,'''SELECT stream_path FROM cameras WHERE tenant_id=%s AND id=%s
        AND deleted_at IS NULL''',(ctx.tenant_id,camera_id))
    if not camera:raise HTTPException(404,'Camera not found')
    assignment=db.one(ctx.connection,'''SELECT n.webrtc_base FROM camera_assignments a
        JOIN media_nodes n ON a.node_id=n.id WHERE a.tenant_id=%s AND a.camera_id=%s
        AND a.lease_until>now() AND n.active''',(ctx.tenant_id,camera_id))
    if not assignment:raise HTTPException(503,'No healthy media assignment')
    base=assignment['webrtc_base']
    token=routes.issue(ctx.tenant_id,camera_id,camera['stream_path'],ctx.subject)
    return {'whep_url':f'{base.rstrip("/")}/{camera["stream_path"]}/whep',
            'token':token,'expires_in_seconds':180}
