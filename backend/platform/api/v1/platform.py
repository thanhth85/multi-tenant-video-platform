"""Platform Manager/Operator operations; PostgreSQL functions enforce assignment again."""
from collections import Counter
import os
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from psycopg.errors import ForeignKeyViolation, InsufficientPrivilege, InvalidParameterValue, UniqueViolation

from backend.platform.infrastructure.oidc_admin.client import (
    AdminNotConfigured, IdentityExists, IdentityRejected, admin as identity_admin,
)
from backend.shared import db
from backend.shared.auth.directory import DirectoryUnavailable, list_logins
from backend.shared.config import settings
from backend.shared.contracts.base import InputModel
from backend.shared.auth.oidc import principal

router = APIRouter()

class OperatorInput(InputModel):
    subject: str = Field(min_length=1, max_length=200)

class TenantInput(InputModel):
    slug: str = Field(pattern=r'^[a-z0-9][a-z0-9-]{2,62}$')
    plan_code: str = Field(min_length=1, max_length=60)
    plan_version: int = Field(ge=1)
    site_name: str = Field(min_length=1, max_length=100)
    manager_subject: str = Field(min_length=1, max_length=200)

class SiteManagerInput(InputModel):
    site_name: str = Field(min_length=1, max_length=100)
    manager_subject: str = Field(min_length=1, max_length=200)

class SubscriptionInput(InputModel):
    plan_code: str = Field(min_length=1, max_length=60)
    plan_version: int = Field(ge=1)

class IdentityInput(InputModel):
    username: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    temporary_password: str = Field(min_length=12, max_length=200)

def platform_context(claims=Depends(principal)):
    with db.transaction(subject=claims['sub']) as conn:
        row = db.one(conn, 'SELECT platform_role() AS role')
        if not row or row['role'] not in (1, 2):
            raise HTTPException(403, 'Platform role required')
        yield conn, row['role']

@router.get('/api/v1/platform/config')
def config():
    return {'issuer': settings.OIDC_ISSUER,
            'client_id': os.environ.get('OIDC_CLIENT_ID', 'platform-web'),
            'audience': os.environ.get('OIDC_AUDIENCE', 'platform-api')}

@router.get('/api/v1/platform/me')
def me(claims=Depends(principal), context=Depends(platform_context)):
    _conn, role = context
    return {'subject': claims['sub'], 'platform_role': 'manager' if role == 1 else 'operator',
            'tenants': []}

@router.get('/api/v1/platform/overview')
def overview(days: int = 30, context=Depends(platform_context)):
    if not 7 <= days <= 90:
        raise HTTPException(400, 'days must be between 7 and 90')
    conn, _ = context
    rows = db.all_rows(conn, 'SELECT * FROM platform_tenant_stats()')
    conn.execute('SELECT record_platform_access(%s)', ('platform.overview',))
    as_of = datetime.now(timezone.utc)
    first_day = as_of.date() - timedelta(days=days-1)
    registrations = Counter(row['created_at'].date() for row in rows)
    trend = [{'day': (first_day+timedelta(days=n)).isoformat(),
              'registered': registrations[first_day+timedelta(days=n)]} for n in range(days)]
    plans = Counter(row['plan_code'] for row in rows)
    totals = {key: sum(row[key] for row in rows)
              for key in ('registered', 'online', 'offline', 'reconnecting', 'unknown')}
    return {'as_of': as_of, 'tenant_count': len(rows),
            'new_tenants': sum(row['created_at'].date()>=first_day for row in rows),
            **totals, 'registrations': trend,
            'plans': [{'code': key, 'tenants': value} for key,value in sorted(plans.items())],
            'attention': sorted(rows, key=lambda row: (row['offline']+row['unknown'],row['registered']),
                                reverse=True)[:10]}

@router.get('/api/v1/platform/tenants')
def tenants(q: str = '', limit: int = 25, offset: int = 0, context=Depends(platform_context)):
    if not 1 <= limit <= 100 or offset < 0 or len(q) > 100:
        raise HTTPException(400, 'Invalid filter or pagination')
    conn, _ = context
    rows = db.all_rows(conn, 'SELECT * FROM platform_tenant_stats()')
    conn.execute('SELECT record_platform_access(%s)', ('platform.tenants',))
    filtered = [row for row in rows if q.casefold() in row['slug'].casefold()]
    return {'as_of': datetime.now(timezone.utc), 'total': len(filtered),
            'tenants': filtered[offset:offset+limit]}

@router.post('/api/v1/platform/operators', status_code=201)
def create_operator(payload: OperatorInput, context=Depends(platform_context)):
    conn, role = context
    if role != 1: raise HTTPException(403, 'Platform Manager required')
    try:
        return db.one(conn, 'SELECT * FROM platform_create_operator(%s)', (payload.subject,))
    except UniqueViolation as exc:
        raise HTTPException(409, 'Operator already exists') from exc

def _login_names():
    try:
        return {row['subject']: row['username'] for row in list_logins()}
    except DirectoryUnavailable:
        return {}

@router.get('/api/v1/platform/directory')
def directory(context=Depends(platform_context)):
    conn, _role = context
    try:
        logins = list_logins()
    except DirectoryUnavailable as exc:
        raise HTTPException(503, 'Login directory is unavailable') from exc
    rows = db.all_rows(conn, 'SELECT id, slug FROM platform_tenant_stats()')
    return {'logins': logins, 'tenants': [{'id': row['id'], 'slug': row['slug']} for row in rows]}

@router.get('/api/v1/platform/operators')
def operators(context=Depends(platform_context)):
    conn, role = context
    if role != 1: raise HTTPException(403, 'Platform Manager required')
    names = _login_names()
    slugs = {row['id']: row['slug'] for row in db.all_rows(conn, 'SELECT id, slug FROM platform_tenant_stats()')}
    operators_rows = []
    for row in db.all_rows(conn, 'SELECT * FROM platform_list_operators()'):
        operators_rows.append({**row, 'username': names.get(row['subject'], 'unknown login'),
            'tenants': [{'id': tenant_id, 'slug': slugs.get(tenant_id, 'unknown tenant')}
                        for tenant_id in row['tenant_ids']]})
    return {'operators': operators_rows}

@router.put('/api/v1/platform/operators/{subject}/tenants/{tenant_id}')
def assign_tenant(subject: str, tenant_id: UUID, context=Depends(platform_context)):
    conn, role = context
    if role != 1: raise HTTPException(403, 'Platform Manager required')
    try:
        db.one(conn, 'SELECT platform_assign_tenant(%s,%s)', (subject, tenant_id))
    except InvalidParameterValue as exc:
        raise HTTPException(404, 'Operator or tenant not found') from exc
    return {'assigned': True}

@router.delete('/api/v1/platform/operators/{subject}/tenants/{tenant_id}')
def unassign_tenant(subject: str, tenant_id: UUID, context=Depends(platform_context)):
    conn, role = context
    if role != 1: raise HTTPException(403, 'Platform Manager required')
    db.one(conn, 'SELECT platform_unassign_tenant(%s,%s)', (subject, tenant_id))
    return {'deleted': True}

@router.post('/api/v1/platform/tenants', status_code=202)
def create_tenant(payload: TenantInput, context=Depends(platform_context)):
    conn, _ = context
    try:
        row = db.one(conn, 'SELECT * FROM platform_create_tenant(%s,%s,%s,%s,%s)',
            (payload.slug,payload.plan_code,payload.plan_version,
             payload.site_name,payload.manager_subject))
    except InsufficientPrivilege as exc:
        raise HTTPException(403, 'Platform role required') from exc
    except UniqueViolation as exc:
        raise HTTPException(409, 'Tenant already exists') from exc
    except ForeignKeyViolation as exc:
        raise HTTPException(400, 'Plan and version not found') from exc
    except InvalidParameterValue as exc:
        raise HTTPException(422, 'Invalid tenant input') from exc
    return {'id': row['id'], 'slug': payload.slug, 'operation_id': row['operation_id'],
            'status': 'provisioning'}

@router.post('/api/v1/platform/tenants/{tenant_id}/site-managers', status_code=202)
def create_site_manager(tenant_id: UUID, payload: SiteManagerInput,
                        context=Depends(platform_context)):
    conn, _ = context
    try:
        row = db.one(conn, 'SELECT * FROM platform_add_site_manager(%s,%s,%s)',
                     (tenant_id,payload.site_name,payload.manager_subject))
    except InsufficientPrivilege as exc:
        raise HTTPException(403, 'Tenant not assigned') from exc
    except ForeignKeyViolation as exc:
        raise HTTPException(404, 'Tenant not found') from exc
    except UniqueViolation as exc:
        raise HTTPException(409, 'Site exists or subject has another tenant role') from exc
    except InvalidParameterValue as exc:
        raise HTTPException(422, 'Invalid site or manager') from exc
    return {**row, 'status': 'provisioning'}

@router.get('/api/v1/platform/operations/{operation_id}')
def operation(operation_id: UUID, context=Depends(platform_context)):
    conn, _ = context
    row = db.one(conn, 'SELECT * FROM platform_operation(%s)', (operation_id,))
    if not row:
        raise HTTPException(404, 'Operation not found')
    return row

@router.get('/api/v1/platform/plans')
def plans(context=Depends(platform_context)):
    conn, _ = context
    return {'plans': db.all_rows(conn, 'SELECT * FROM platform_list_plans()')}

@router.put('/api/v1/platform/tenants/{tenant_id}/subscription', status_code=202)
def set_subscription(tenant_id: UUID, payload: SubscriptionInput, context=Depends(platform_context)):
    conn, _ = context
    try:
        row = db.one(conn, 'SELECT * FROM platform_set_subscription(%s,%s,%s)',
                     (tenant_id, payload.plan_code, payload.plan_version))
    except InsufficientPrivilege as exc:
        raise HTTPException(403, 'Tenant not assigned') from exc
    except ForeignKeyViolation as exc:
        raise HTTPException(404, 'Active tenant or plan not found') from exc
    return {**row, 'status': 'provisioning'}

@router.post('/api/v1/platform/identities', status_code=201)
def create_identity(payload: IdentityInput, context=Depends(platform_context)):
    _conn, role = context
    if role != 1:
        raise HTTPException(403, 'Platform Manager required')
    try:
        return identity_admin.create_login(payload.username, payload.email, payload.temporary_password)
    except AdminNotConfigured as exc:
        raise HTTPException(503, 'OIDC admin is not configured') from exc
    except IdentityExists as exc:
        raise HTTPException(409, 'Identity already exists') from exc
    except IdentityRejected as exc:
        raise HTTPException(502, 'OIDC admin rejected the request') from exc
