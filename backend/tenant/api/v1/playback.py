"""Tenant-scoped recording catalogue and authenticated byte-range playback."""
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from backend.shared import db
from backend.shared.config import settings
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role

router=APIRouter()

def object_client():
    from minio import Minio
    if not settings.OBJECT_ACCESS_KEY or not settings.OBJECT_SECRET_KEY:
        raise HTTPException(503,'Object storage unavailable')
    return Minio(settings.OBJECT_ENDPOINT,access_key=settings.OBJECT_ACCESS_KEY,
                 secret_key=settings.OBJECT_SECRET_KEY,secure=settings.OBJECT_SECURE)

@router.get('/api/v1/tenants/{tenant_id}/recordings')
def list_recordings(camera_id:UUID|None=None,limit:int=100,before:UUID|None=None,
                    ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'viewer','operator','manager')
    if not 1<=limit<=100:raise HTTPException(400,'Invalid limit')
    rows=db.all_rows(ctx.connection,'''SELECT r.id,r.camera_id,r.starts_at,r.ends_at,r.size_bytes,
        r.sha256,r.policy_version,r.retention_until,r.legal_hold,r.state
        FROM recordings r WHERE r.tenant_id=%s AND r.state='ready'
        AND (r.retention_until>now() OR r.legal_hold)
        AND (%s::uuid IS NULL OR r.camera_id=%s::uuid)
        AND (%s::uuid IS NULL OR (r.starts_at,r.id)<
            (SELECT starts_at,id FROM recordings WHERE tenant_id=%s AND id=%s::uuid))
        ORDER BY r.starts_at DESC,r.id DESC LIMIT %s''',
        (ctx.tenant_id,camera_id,camera_id,before,ctx.tenant_id,before,limit))
    return {'recordings':rows}

@router.get('/api/v1/tenants/{tenant_id}/recordings/{recording_id}/content')
def content(recording_id:UUID,range_header:str|None=Header(None,alias='Range'),
            ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'viewer','operator','manager')
    row=db.one(ctx.connection,'''SELECT object_key,size_bytes FROM recordings
        WHERE tenant_id=%s AND id=%s AND state='ready' AND
        (retention_until>now() OR legal_hold)''',(ctx.tenant_id,recording_id))
    if not row:raise HTTPException(404,'Recording not found')
    size=row['size_bytes']; start=0; end=size-1
    if range_header:
        import re
        match=re.fullmatch(r'bytes=(\d+)-(\d*)',range_header)
        if not match:raise HTTPException(416,'Unsupported byte range')
        start=int(match.group(1)); end=min(int(match.group(2)),end) if match.group(2) else end
        if start>=size or end<start:raise HTTPException(416,'Invalid byte range')
    try:obj=object_client().get_object(settings.OBJECT_BUCKET,row['object_key'],
                                       offset=start,length=end-start+1)
    except Exception as exc:raise HTTPException(503,'Recording object unavailable') from exc
    def chunks():
        try:
            for part in obj.stream(64*1024):yield part
        finally:
            obj.close();obj.release_conn()
    headers={'Accept-Ranges':'bytes','Cache-Control':'private, no-store',
             'Content-Length':str(end-start+1)}
    if range_header:headers['Content-Range']=f'bytes {start}-{end}/{size}'
    return StreamingResponse(chunks(),status_code=206 if range_header else 200,
                             media_type='video/mp4',headers=headers)

@router.put('/api/v1/tenants/{tenant_id}/recordings/{recording_id}/legal-hold')
def legal_hold(recording_id:UUID,enabled:bool,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    row=db.one(ctx.connection,'''UPDATE recordings SET legal_hold=%s
        WHERE tenant_id=%s AND id=%s AND state='ready' RETURNING id,legal_hold''',
        (enabled,ctx.tenant_id,recording_id))
    if not row:raise HTTPException(404,'Recording not found')
    record(ctx,'recording.legal_hold',recording_id,{'enabled':enabled})
    return row
