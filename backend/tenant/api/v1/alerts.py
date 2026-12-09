"""Tenant alerts and manually triggered event recording windows."""
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from backend.shared.contracts.base import InputModel
from backend.shared import db
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role

router=APIRouter()

class Trigger(InputModel):
    camera_id:UUID
    starts_at:datetime
    ends_at:datetime
    kind:str=Field(min_length=1,max_length=60)

@router.post('/api/v1/tenants/{tenant_id}/recording-events',status_code=201)
def trigger(payload:Trigger,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator')
    if (payload.starts_at.tzinfo is None or payload.ends_at.tzinfo is None
            or payload.ends_at<=payload.starts_at):raise HTTPException(400,'Invalid event window')
    if not db.one(ctx.connection,'SELECT id FROM cameras WHERE tenant_id=%s AND id=%s AND deleted_at IS NULL',
                  (ctx.tenant_id,payload.camera_id)):
        raise HTTPException(404,'Camera not found')
    return db.one(ctx.connection,'''INSERT INTO recording_events
        (tenant_id,camera_id,starts_at,ends_at,kind,created_by)
        VALUES(%s,%s,%s,%s,%s,%s) RETURNING *''',
        (ctx.tenant_id,payload.camera_id,payload.starts_at,payload.ends_at,
         payload.kind,ctx.subject))

@router.get('/api/v1/tenants/{tenant_id}/alerts')
def alerts(limit:int=50,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'viewer','operator','manager')
    if not 1<=limit<=100:raise HTTPException(400,'Invalid limit')
    return {'alerts':db.all_rows(ctx.connection,'''SELECT id,camera_id,kind,detail,occurred_at,acknowledged_at
        FROM alerts WHERE tenant_id=%s ORDER BY id DESC LIMIT %s''',(ctx.tenant_id,limit))}

@router.post('/api/v1/tenants/{tenant_id}/alerts/{alert_id}/acknowledge')
def acknowledge(alert_id:int,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator')
    row=db.one(ctx.connection,'''UPDATE alerts SET acknowledged_at=COALESCE(acknowledged_at,now())
        WHERE tenant_id=%s AND id=%s RETURNING id,acknowledged_at''',(ctx.tenant_id,alert_id))
    if not row:raise HTTPException(404,'Alert not found')
    return row
