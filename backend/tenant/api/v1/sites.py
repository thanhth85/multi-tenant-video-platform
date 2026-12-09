"""Tenant site administration and short-lived gateway enrollment."""
from hashlib import sha256
import secrets
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Response
from backend.shared import db
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role

router=APIRouter()

@router.get('/api/v1/tenants/{tenant_id}/sites')
def list_sites(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator','viewer')
    return {'sites':db.all_rows(ctx.connection,"SELECT id,name FROM sites WHERE tenant_id=%s AND status='active' ORDER BY name",(ctx.tenant_id,))}

@router.post('/api/v1/tenants/{tenant_id}/sites/{site_id}/gateways',status_code=201)
def create_gateway(site_id:UUID,response:Response,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    if not db.one(ctx.connection,"SELECT id FROM sites WHERE tenant_id=%s AND id=%s AND status='active'",(ctx.tenant_id,site_id)):
        raise HTTPException(404,'Site not found')
    secret=secrets.token_urlsafe(32)
    gateway_id=uuid4()
    ctx.connection.execute('''INSERT INTO gateway_agents(id,tenant_id,site_id,secret_hash)
        VALUES(%s,%s,%s,%s)''',(gateway_id,ctx.tenant_id,site_id,sha256(secret.encode()).digest()))
    record(ctx,'gateway.enroll',gateway_id,{'site_id':str(site_id)})
    response.headers['Cache-Control']='no-store'
    return {'gateway_id':gateway_id,'site_id':site_id,'secret':secret,
            'note':'Copy once into the gateway secret store; never use the demo fixture secret.'}
