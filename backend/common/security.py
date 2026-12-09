"""OIDC access-token verification; tenant membership always comes from PostgreSQL."""
from dataclasses import dataclass
from uuid import UUID
import hmac
import re

from fastapi import Header, HTTPException, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from . import db, settings

_bearer = HTTPBearer(auto_error=False)
_jwks_client = None
TENANT_ROLES = {1:'manager',2:'operator',3:'viewer',4:'billing'}
ROLE_CODES = {name:code for code,name in TENANT_ROLES.items()}
PATH_RE = re.compile(r'^t/([0-9a-f-]{36})/([a-zA-Z0-9_-]{1,100})$')


def verify_access_token(token):
    global _jwks_client
    if not token:
        raise HTTPException(401, 'Missing access token')
    try:
        if _jwks_client is None:
            _jwks_client = jwt.PyJWKClient(settings.OIDC_JWKS_URL, cache_jwk_set=True, lifespan=300)
        key = _jwks_client.get_signing_key_from_jwt(token)
        return jwt.decode(token, key.key, algorithms=['RS256','ES256'],
                          issuer=settings.OIDC_ISSUER, audience=settings.OIDC_AUDIENCE,
                          options={'require': ['exp','iat','iss','sub','aud']})
    except (jwt.PyJWTError, jwt.exceptions.PyJWKClientError, ValueError) as exc:
        raise HTTPException(401, 'Invalid or expired access token') from exc


def principal(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    return verify_access_token(credentials.credentials if credentials else None)


@dataclass
class TenantContext:
    connection: object
    tenant_id: UUID
    subject: str
    role: str


def tenant_context(tenant_id: UUID, claims=Depends(principal)):
    subject = claims['sub']
    with db.transaction(subject=subject, tenant_id=tenant_id) as connection:
        member = db.one(connection, '''SELECT m.role FROM tenant_memberships m JOIN tenants t ON t.id=m.tenant_id
            WHERE m.tenant_id=%s AND m.subject=%s AND t.status='active' ''',
                        (tenant_id,subject))
        if not member:
            raise HTTPException(404, 'Tenant not found')
        yield TenantContext(connection,tenant_id,subject,TENANT_ROLES[member['role']])


def require_role(ctx, *roles):
    if ctx.role not in roles:
        raise HTTPException(403, 'Insufficient tenant role')


def require_full_tenant_scope(ctx):
    result = db.one(ctx.connection, 'SELECT tenant_all_sites(%s) AS allowed', (ctx.tenant_id,))
    if not result or not result['allowed']:
        raise HTTPException(403, 'This action requires access to every site')


def parse_path(path):
    match = PATH_RE.fullmatch(path or '')
    if not match:
        raise ValueError('Invalid tenant media path')
    return UUID(match.group(1)), match.group(2)


def secret_matches(expected, provided):
    return bool(expected and provided and hmac.compare_digest(expected, provided))
