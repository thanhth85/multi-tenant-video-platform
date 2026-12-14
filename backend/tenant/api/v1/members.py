"""Tenant Manager delegates only the sites they already control."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import InsufficientPrivilege, UniqueViolation
from pydantic import Field

from backend.shared import db
from backend.shared.auth.accounts import (
    AccountExists, AccountRejected, AccountUnavailable, abandon, create_user, deliver_password,
    issue_password, set_enabled,
)
from backend.shared.auth.directory import DirectoryUnavailable, list_logins
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.shared.contracts.base import InputModel
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role
from backend.tenant.domain.roles import ROLE_CODES, TENANT_ROLES

router = APIRouter()

class MemberInput(InputModel):
    subject: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern='^(operator|viewer|billing)$')
    site_ids: list[UUID] = Field(min_length=1, max_length=100)

class AccountInput(InputModel):
    username: str = Field(pattern=r'^[a-z][a-z0-9._-]{1,62}$')
    email: str = Field(pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$', max_length=200)
    role: str = Field(pattern='^(operator|viewer|billing)$')
    site_ids: list[UUID] = Field(min_length=1, max_length=100)

class StatusInput(InputModel):
    status: int

def own_sites(ctx):
    return {row['site_id'] for row in db.all_rows(ctx.connection,
        'SELECT site_id FROM tenant_site_grants WHERE tenant_id=%s AND subject=%s',
        (ctx.tenant_id,ctx.subject))}

@router.get('/api/v1/tenants/{tenant_id}/members')
def members(ctx: TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    rows=db.all_rows(ctx.connection,'''SELECT m.subject,m.role,m.username,m.email,m.status,
        COALESCE(array_agg(g.site_id ORDER BY g.site_id) FILTER (WHERE g.site_id IS NOT NULL),
          ARRAY[]::uuid[]) AS site_ids
        FROM tenant_memberships m LEFT JOIN tenant_site_grants g
          ON g.tenant_id=m.tenant_id AND g.subject=m.subject
        WHERE m.tenant_id=%s AND m.status<>-1
        GROUP BY m.subject,m.role,m.username,m.email,m.status
        ORDER BY m.role,m.username NULLS LAST''',(ctx.tenant_id,))
    try:
        names = {row['subject']: row['username'] for row in list_logins()}
    except DirectoryUnavailable:
        names = {}
    return {'members':[{**row,'role':TENANT_ROLES[row['role']],
        'username': row['username'] or names.get(row['subject'], 'unknown login')} for row in rows]}

@router.get('/api/v1/tenants/{tenant_id}/logins')
def logins(ctx: TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    try:
        return {'logins': list_logins()}
    except DirectoryUnavailable as exc:
        raise HTTPException(503, 'Login directory is unavailable') from exc

@router.put('/api/v1/tenants/{tenant_id}/members')
def put_member(payload:MemberInput,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    if payload.subject==ctx.subject or len(set(payload.site_ids))!=len(payload.site_ids):
        raise HTTPException(422,'Invalid member or duplicate sites')
    available=own_sites(ctx)
    if not set(payload.site_ids)<=available:
        raise HTTPException(403,'Cannot delegate a site you do not manage')
    conn=ctx.connection
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(ctx.tenant_id),))
    existing=db.one(conn,'SELECT tenant_member_role(%s,%s) AS role',
                    (ctx.tenant_id,payload.subject))
    if existing['role']==1:
        raise HTTPException(403,'Only the Platform provisioner can assign a Tenant Manager')
    if existing['role'] is not None and not db.one(conn,'SELECT tenant_can_manage_member(%s,%s) AS allowed',
                               (ctx.tenant_id,payload.subject))['allowed']:
        raise HTTPException(403,'Member has grants outside your sites')
    if existing['role'] is not None:
        conn.execute('UPDATE tenant_memberships SET role=%s WHERE tenant_id=%s AND subject=%s',
                     (ROLE_CODES[payload.role],ctx.tenant_id,payload.subject))
    else:
        conn.execute('INSERT INTO tenant_memberships(tenant_id,subject,role) VALUES(%s,%s,%s)',
                     (ctx.tenant_id,payload.subject,ROLE_CODES[payload.role]))
    conn.execute('DELETE FROM tenant_site_grants WHERE tenant_id=%s AND subject=%s',
                 (ctx.tenant_id,payload.subject))
    for site in payload.site_ids:
        conn.execute('''INSERT INTO tenant_site_grants(tenant_id,subject,site_id,granted_by)
                        VALUES(%s,%s,%s,%s)''',(ctx.tenant_id,payload.subject,site,ctx.subject))
    record(ctx,'member.upsert',payload.subject,
           {'role':payload.role,'site_ids':[str(site) for site in payload.site_ids]})
    return {'subject':payload.subject,'role':payload.role,'site_ids':payload.site_ids}

@router.delete('/api/v1/tenants/{tenant_id}/members/{subject}')
def delete_member(subject:str,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    if subject==ctx.subject or not db.one(ctx.connection,
       'SELECT tenant_can_manage_member(%s,%s) AS allowed',(ctx.tenant_id,subject))['allowed']:
        raise HTTPException(404,'Delegated member not found')
    ctx.connection.execute('DELETE FROM tenant_site_grants WHERE tenant_id=%s AND subject=%s',
                           (ctx.tenant_id,subject))
    ctx.connection.execute('DELETE FROM tenant_memberships WHERE tenant_id=%s AND subject=%s AND role<>1',
                           (ctx.tenant_id,subject))
    record(ctx,'member.delete',subject)
    return {'deleted':True}

def _published(email, username, password):
    try:
        if deliver_password(email, username, password, 'tenant'):
            return {'username': username, 'password': None, 'emailed': True}
    except (OSError, ValueError):
        pass
    return {'username': username, 'password': password, 'emailed': False}

@router.post('/api/v1/tenants/{tenant_id}/accounts', status_code=201)
def create_account(payload: AccountInput, ctx: TenantContext=Depends(tenant_context)):
    require_role(ctx, 'manager')
    if len(set(payload.site_ids)) != len(payload.site_ids):
        raise HTTPException(422, 'Duplicate sites')
    if not set(payload.site_ids) <= own_sites(ctx):
        raise HTTPException(403, 'Cannot delegate a site you do not manage')
    password = issue_password()
    try:
        subject = create_user(payload.username, payload.email, password, 'tenant')
    except AccountUnavailable as exc:
        raise HTTPException(503, 'OIDC admin is not configured') from exc
    except AccountExists as exc:
        raise HTTPException(409, 'That username already exists') from exc
    except AccountRejected as exc:
        raise HTTPException(502, 'OIDC admin rejected the account') from exc
    conn = ctx.connection
    try:
        conn.execute('''INSERT INTO tenant_memberships(tenant_id,subject,role,username,email,status)
                        VALUES(%s,%s,%s,%s,%s,1)''',
                     (ctx.tenant_id, subject, ROLE_CODES[payload.role], payload.username, payload.email))
        for site in payload.site_ids:
            conn.execute('''INSERT INTO tenant_site_grants(tenant_id,subject,site_id,granted_by)
                            VALUES(%s,%s,%s,%s)''', (ctx.tenant_id, subject, site, ctx.subject))
    except UniqueViolation as exc:
        abandon(subject)
        raise HTTPException(409, 'That username or email is already in use') from exc
    except InsufficientPrivilege as exc:
        abandon(subject)
        raise HTTPException(403, 'Insufficient tenant role') from exc
    record(ctx, 'member.create', subject, {'role': payload.role})
    return {'subject': subject, 'role': payload.role, **_published(payload.email, payload.username, password)}

@router.post('/api/v1/tenants/{tenant_id}/accounts/{subject}/status')
def account_status(subject: str, payload: StatusInput, ctx: TenantContext=Depends(tenant_context)):
    require_role(ctx, 'manager')
    if payload.status not in (1, 2, 3, -1):
        raise HTTPException(422, 'Status must be active, inactive, blocked, or deleted')
    if subject == ctx.subject:
        raise HTTPException(422, 'You cannot change your own account')
    updated = db.one(ctx.connection, '''UPDATE tenant_memberships SET status=%s
        WHERE tenant_id=%s AND subject=%s AND role<>1 RETURNING subject''',
                     (payload.status, ctx.tenant_id, subject))
    if not updated:
        raise HTTPException(404, 'Delegated member not found')
    sign_in_updated = True
    try:
        set_enabled(subject, payload.status == 1)
    except (AccountUnavailable, AccountRejected):
        sign_in_updated = False
    record(ctx, 'member.status', subject, {'status': payload.status})
    return {'subject': subject, 'status': payload.status, 'sign_in_updated': sign_in_updated}
