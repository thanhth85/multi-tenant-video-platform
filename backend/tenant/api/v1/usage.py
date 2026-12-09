"""Usage routes."""
from fastapi import APIRouter, Depends, HTTPException
from backend.shared import db
from backend.tenant.domain.pricing import month_bounds, replay_invoice
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role, require_full_tenant_scope
from backend.tenant.infrastructure.tenantdb.registry import get_plan

router = APIRouter()


@router.get('/api/v1/tenants/{tenant_id}/usage')
def usage(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    plan=get_plan(ctx.connection,ctx.tenant_id)
    balance=db.one(ctx.connection,'''SELECT COALESCE(SUM(hot_delta_bytes),0) AS hot_bytes,
        COALESCE(SUM(archive_delta_bytes),0) AS archive_bytes
        FROM usage_events WHERE tenant_id=%s''',(ctx.tenant_id,))
    hot=max(0,balance['hot_bytes'])
    return {'hot_bytes':hot,'archive_bytes':max(0,balance['archive_bytes']),
            'hot_included_bytes':int(plan['hot_included_tb']*10**12),
            'hot_overage_bytes':max(0,hot-int(plan['hot_included_tb']*10**12)),
            'storage_quota_mode':'soft_alert',
            'events':db.all_rows(ctx.connection,'''SELECT event_key,occurred_at,hot_delta_bytes,
                archive_delta_bytes,egress_bytes,policy_version FROM usage_events
                WHERE tenant_id=%s ORDER BY occurred_at DESC,id DESC LIMIT 50''',(ctx.tenant_id,))}



@router.get('/api/v1/tenants/{tenant_id}/invoice-preview')
def invoice_preview(month:str,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    require_full_tenant_scope(ctx)
    try:
        _,end=month_bounds(month)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    rows=db.all_rows(ctx.connection,'''SELECT * FROM usage_events WHERE tenant_id=%s AND occurred_at<%s
        ORDER BY occurred_at,id''',(ctx.tenant_id,end))
    return replay_invoice(get_plan(ctx.connection,ctx.tenant_id),month,rows)



