"""Tenant request scope. SQL stays on the TenantDB connection of this request."""
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException

from backend.shared import db
from backend.shared.auth.oidc import principal
from backend.tenant.domain.roles import TENANT_ROLES


@dataclass
class TenantContext:
    connection: object
    tenant_id: UUID
    subject: str
    role: str


def tenant_context(tenant_id: UUID, claims=Depends(principal)):
    subject = claims['sub']
    with db.transaction(subject=subject, tenant_id=tenant_id) as connection:
        member = db.one(connection, """SELECT m.role FROM tenant_memberships m JOIN tenants t ON t.id=m.tenant_id
            WHERE m.tenant_id=%s AND m.subject=%s AND m.status=1 AND t.status='active' """,
                        (tenant_id, subject))
        if not member:
            raise HTTPException(404, 'Tenant not found')
        yield TenantContext(connection, tenant_id, subject, TENANT_ROLES[member['role']])


def require_role(ctx, *roles):
    if ctx.role not in roles:
        raise HTTPException(403, 'Insufficient tenant role')


def require_full_tenant_scope(ctx):
    result = db.one(ctx.connection, 'SELECT tenant_all_sites(%s) AS allowed', (ctx.tenant_id,))
    if not result or not result['allowed']:
        raise HTTPException(403, 'This action requires access to every site')
