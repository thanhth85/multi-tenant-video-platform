"""Policies routes."""
from fastapi import APIRouter, Depends, HTTPException
from backend.shared import db
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.tenant.api.v1.schemas.policy import PolicyInput, EstimateInput
from backend.tenant.domain.pricing import simulate
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role, require_full_tenant_scope
from backend.shared.auth.oidc import principal
from backend.tenant.infrastructure.tenantdb.registry import get_plan

router = APIRouter()


@router.get('/api/v1/plans')
def plans(_claims=Depends(principal)):
    with db.transaction(subject=_claims['sub']) as conn:
        member = db.one(conn,'''SELECT 1 FROM tenant_memberships WHERE subject=%s
            AND role IN (1,4) LIMIT 1''',(_claims['sub'],))
        if not member:
            raise HTTPException(403,'Plan catalog requires a manager or billing role')
        return {'plans':db.all_rows(conn,'SELECT * FROM plans ORDER BY code,version')}


@router.get('/api/v1/tenants/{tenant_id}/policy')
def policy(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    row=db.one(ctx.connection,'SELECT * FROM tenant_policies WHERE tenant_id=%s ORDER BY version DESC LIMIT 1',
               (ctx.tenant_id,))
    return row or {}



@router.put('/api/v1/tenants/{tenant_id}/policy')
def change_policy(payload:PolicyInput,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    require_full_tenant_scope(ctx)
    conn=ctx.connection
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(ctx.tenant_id),))
    plan=get_plan(conn,ctx.tenant_id)
    if payload.retention_days>plan['max_retention_days']:
        raise HTTPException(409,'Retention exceeds plan entitlement')
    previous=db.one(conn,'''SELECT version FROM tenant_policies WHERE tenant_id=%s
        ORDER BY version DESC LIMIT 1''',(ctx.tenant_id,))
    if not previous or previous['version']!=payload.if_match_version:
        raise HTTPException(409,'Policy version changed; reload and retry')
    version=previous['version']+1
    row=db.one(conn,'''INSERT INTO tenant_policies
        (tenant_id,version,record_mode,retention_days,created_by)
        VALUES(%s,%s,%s,%s,%s) RETURNING *''',
        (ctx.tenant_id,version,payload.record_mode,payload.retention_days,ctx.subject))
    record(ctx,'policy.change',version,{'record_mode':payload.record_mode,'retention_days':payload.retention_days})
    return row



@router.post('/api/v1/tenants/{tenant_id}/simulate')
def estimate(payload:EstimateInput,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    try:
        return simulate(get_plan(ctx.connection,ctx.tenant_id),payload.cameras,
            payload.bitrate_mbps,payload.retention_days,payload.record_mode,
            payload.event_duty_cycle,payload.archive_tb,payload.egress_tb)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc

