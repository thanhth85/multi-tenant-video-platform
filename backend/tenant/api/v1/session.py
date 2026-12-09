"""Auth routes."""
from fastapi import APIRouter, Depends
from backend.shared import db
from backend.shared.config import settings
from backend.shared.auth.oidc import principal

router = APIRouter()


@router.get('/api/v1/tenant/config')
def config():
    return {'issuer':settings.OIDC_ISSUER,'client_id':settings.OIDC_CLIENT_ID,
            'audience':settings.OIDC_AUDIENCE,'whep_base':settings.PUBLIC_WHEP_BASE}



@router.get('/api/v1/tenant/me')
def me(claims=Depends(principal)):
    with db.transaction(subject=claims['sub']) as conn:
        memberships = db.all_rows(conn, '''SELECT tenant_id,role FROM tenant_memberships
            WHERE subject=%s ORDER BY tenant_id''',(claims['sub'],))
    tenants=[]
    for membership in memberships:
        with db.transaction(subject=claims['sub'],tenant_id=membership['tenant_id']) as conn:
            tenant=db.one(conn,"SELECT slug FROM tenants WHERE id=%s AND status='active'",(membership['tenant_id'],))
        if tenant:
            from backend.tenant.domain.roles import TENANT_ROLES
            tenants.append({**membership,'role':TENANT_ROLES[membership['role']],
                            'slug':tenant['slug']})
    return {'subject':claims['sub'],'tenants':tenants}

