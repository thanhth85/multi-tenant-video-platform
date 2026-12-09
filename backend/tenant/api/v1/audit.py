"""Read-only tenant audit feed."""
from fastapi import APIRouter, Depends, HTTPException
from backend.shared import db
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role
router=APIRouter()

@router.get('/api/v1/tenants/{tenant_id}/audit')
def list_audit(limit:int=50,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    if not 1<=limit<=100:raise HTTPException(400,'Invalid limit')
    return {'events':db.all_rows(ctx.connection,'''SELECT id,actor,action,target,detail,occurred_at
        FROM audit_events WHERE tenant_id=%s ORDER BY id DESC LIMIT %s''',(ctx.tenant_id,limit))}
