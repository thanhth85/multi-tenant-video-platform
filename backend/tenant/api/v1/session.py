"""Auth routes."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from backend.shared import db
from backend.shared.auth.accounts import AccountRejected, AccountUnavailable, password_grant
from backend.shared.auth.oidc import principal, verify_access_token
from backend.shared.config import settings
from backend.shared.contracts.base import InputModel

router = APIRouter()


class LoginInput(InputModel):
    login: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


@router.get('/api/v1/tenant/config')
def config():
    return {'issuer':settings.OIDC_ISSUER,'client_id':settings.OIDC_CLIENT_ID,
            'audience':settings.OIDC_AUDIENCE,'whep_base':settings.PUBLIC_WHEP_BASE}



@router.post('/api/v1/tenant/login')
def login(payload: LoginInput):
    with db.transaction() as conn:
        rows = db.all_rows(conn, 'SELECT * FROM tenant_account_for_login(%s)', (payload.login,))
    if len(rows) != 1:
        raise HTTPException(401, 'No tenant account uses that username or email. Platform users sign in on the Platform Console.')
    account = rows[0]
    if account['status'] != 1:
        raise HTTPException(403, 'This account is inactive, blocked, or deleted, so it cannot sign in.')
    try:
        tokens = password_grant(settings.OIDC_CLIENT_ID, account['username'], payload.password)
        claims = verify_access_token(tokens['access_token'])
    except AccountUnavailable as exc:
        raise HTTPException(503, 'Sign-in is unavailable. Try again in a moment.') from exc
    except AccountRejected as exc:
        raise HTTPException(401, 'That password does not match this username.') from exc
    if claims.get('sub') != account['subject']:
        raise HTTPException(401, 'That password does not match this username.')
    return tokens


@router.get('/api/v1/tenant/me')
def me(claims=Depends(principal)):
    with db.transaction(subject=claims['sub']) as conn:
        memberships = db.all_rows(conn, '''SELECT tenant_id,role FROM tenant_memberships
            WHERE subject=%s AND status=1 ORDER BY tenant_id''',(claims['sub'],))
    tenants=[]
    for membership in memberships:
        with db.transaction(subject=claims['sub'],tenant_id=membership['tenant_id']) as conn:
            tenant=db.one(conn,"SELECT slug FROM tenants WHERE id=%s AND status='active'",(membership['tenant_id'],))
        if tenant:
            from backend.tenant.domain.roles import TENANT_ROLES
            tenants.append({**membership,'role':TENANT_ROLES[membership['role']],
                            'slug':tenant['slug']})
    return {'subject':claims['sub'],'tenants':tenants}

