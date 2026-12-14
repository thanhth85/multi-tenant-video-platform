"""Platform account administration. Passwords are returned once and never stored here."""
import smtplib
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.errors import (CheckViolation, ForeignKeyViolation, InsufficientPrivilege,
                            InvalidParameterValue, InvalidTextRepresentation, UniqueViolation)
from pydantic import Field

from backend.shared import db
from backend.shared.auth.accounts import (
    AccountExists, AccountRejected, AccountUnavailable, abandon, create_user, deliver_password,
    issue_password, password_grant, set_enabled,
)
from backend.shared.auth.oidc import principal, verify_access_token
from backend.shared.config import settings
from backend.shared.contracts.base import InputModel

router = APIRouter()
USERNAME = r'^[a-z][a-z0-9._-]{1,62}$'
EMAIL = r'^[^@\s]+@[^@\s]+\.[^@\s]+$'


class LoginInput(InputModel):
    login: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class AccountInput(InputModel):
    username: str = Field(pattern=USERNAME)
    email: str = Field(pattern=EMAIL, max_length=200)


class StatusInput(InputModel):
    status: int


class AllowInput(InputModel):
    cidr: str = Field(min_length=3, max_length=80)
    note: str = Field(default='', max_length=200)


class ConsoleInput(InputModel):
    base: str = Field(min_length=8, max_length=300)


class TenantManagerInput(InputModel):
    tenant_id: UUID
    username: str = Field(pattern=USERNAME)
    email: str = Field(pattern=EMAIL, max_length=200)


class ProvisionInput(InputModel):
    slug: str = Field(pattern=r'^[a-z0-9][a-z0-9-]{2,62}$')
    plan_code: str = Field(min_length=1, max_length=60)
    plan_version: int = Field(ge=1)
    site_name: str = Field(min_length=1, max_length=100)
    username: str = Field(pattern=USERNAME)
    email: str = Field(pattern=EMAIL, max_length=200)


def client_address(request: Request) -> str:
    forwarded = request.headers.get('x-forwarded-for', '')
    if forwarded.strip():
        return forwarded.split(',')[0].strip()
    return request.client.host if request.client else ''


def require_manager_network(conn, request: Request):
    seen = client_address(request)
    row = db.one(conn, 'SELECT platform_ip_allowed(%s) AS allowed', (seen,))
    if not row or not row['allowed']:
        raise HTTPException(403, f'Platform manager changes are limited to approved networks. Detected address: {seen}')


def manager_context(claims=Depends(principal)):
    with db.transaction(subject=claims['sub']) as conn:
        row = db.one(conn, 'SELECT platform_role() AS role')
        if not row or row['role'] not in (1, 2):
            raise HTTPException(403, 'Platform role required')
        yield conn, row['role'], claims


def raise_db(exc):
    if isinstance(exc, InsufficientPrivilege):
        raise HTTPException(403, 'Platform role required') from exc
    if isinstance(exc, UniqueViolation):
        raise HTTPException(409, 'That username or email is already in use') from exc
    if isinstance(exc, (InvalidParameterValue, CheckViolation, InvalidTextRepresentation)):
        raise HTTPException(422, 'The account or network value is not valid') from exc
    if isinstance(exc, ForeignKeyViolation):
        raise HTTPException(404, 'Tenant not found') from exc
    raise exc


def publish(email, username, password, console):
    try:
        if deliver_password(email, username, password, console):
            return {'username': username, 'password': None, 'emailed': True}
    except (OSError, smtplib.SMTPException, ValueError):
        pass
    return {'username': username, 'password': password, 'emailed': False}


def console_url(base, slug):
    if '{slug}' in base:
        return base.replace('{slug}', slug)
    return base.rstrip('/') + '/t/' + slug


@router.post('/api/v1/platform/login')
def login(payload: LoginInput):
    with db.transaction() as conn:
        rows = db.all_rows(conn, 'SELECT * FROM platform_account_for_login(%s)', (payload.login,))
    if len(rows) != 1:
        raise HTTPException(401, 'No platform account uses that username or email. Tenant users sign in on the Tenant Console.')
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


@router.get('/api/v1/platform/accounts')
def accounts(role: str = 'manager', context=Depends(manager_context)):
    conn, caller, _claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    code = 1 if role == 'manager' else 2 if role == 'operator' else 0
    if not code:
        raise HTTPException(422, 'Role must be manager or operator')
    return {'accounts': db.all_rows(conn, 'SELECT * FROM platform_list_accounts(%s)', (code,))}


@router.post('/api/v1/platform/accounts', status_code=201)
def create_account(payload: AccountInput, request: Request, role: str = 'operator',
                   context=Depends(manager_context)):
    conn, caller, claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    code = 1 if role == 'manager' else 2 if role == 'operator' else 0
    if not code:
        raise HTTPException(422, 'Role must be manager or operator')
    if code == 1:
        require_manager_network(conn, request)
    password = issue_password()
    try:
        subject = create_user(payload.username, payload.email, password, 'platform')
    except AccountUnavailable as exc:
        raise HTTPException(503, 'OIDC admin is not configured') from exc
    except AccountExists as exc:
        raise HTTPException(409, 'That username already exists') from exc
    except AccountRejected as exc:
        raise HTTPException(502, 'OIDC admin rejected the account') from exc
    try:
        with db.transaction(subject=claims['sub']) as conn:
            db.one(conn, 'SELECT platform_save_account(%s,%s,%s,%s)',
                   (subject, payload.username, payload.email, code))
    except HTTPException:
        abandon(subject)
        raise
    except (InsufficientPrivilege, UniqueViolation, InvalidParameterValue, CheckViolation,
            InvalidTextRepresentation, ForeignKeyViolation) as exc:
        abandon(subject)
        raise_db(exc)
    return {'subject': subject, **publish(payload.email, payload.username, password, 'platform')}


@router.post('/api/v1/platform/accounts/{subject}/status')
def account_status(subject: str, payload: StatusInput, request: Request, context=Depends(manager_context)):
    conn, caller, claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    if payload.status not in (1, 2, 3, -1):
        raise HTTPException(422, 'Status must be active, inactive, blocked, or deleted')
    if subject == claims['sub']:
        raise HTTPException(422, 'You cannot change your own account')
    target = db.one(conn, '''SELECT role FROM platform_list_accounts(1) WHERE subject=%s
        UNION ALL SELECT role FROM platform_list_accounts(2) WHERE subject=%s''', (subject, subject))
    if not target:
        raise HTTPException(404, 'Account not found')
    if target['role'] == 1:
        require_manager_network(conn, request)
    try:
        db.one(conn, 'SELECT platform_set_account_status(%s,%s)', (subject, payload.status))
    except (InsufficientPrivilege, UniqueViolation, InvalidParameterValue, CheckViolation) as exc:
        raise_db(exc)
    sign_in_updated = True
    try:
        set_enabled(subject, payload.status == 1)
    except (AccountUnavailable, AccountRejected):
        sign_in_updated = False
    return {'subject': subject, 'status': payload.status, 'sign_in_updated': sign_in_updated}


@router.get('/api/v1/platform/allowlist')
def allowlist(context=Depends(manager_context)):
    conn, caller, _claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    return {'allowlist': db.all_rows(conn, 'SELECT * FROM platform_list_allowlist()')}


@router.post('/api/v1/platform/allowlist', status_code=201)
def add_allowlist(payload: AllowInput, request: Request, context=Depends(manager_context)):
    conn, caller, _claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    require_manager_network(conn, request)
    try:
        db.one(conn, 'SELECT platform_add_allowlist(%s,%s)', (payload.cidr, payload.note))
    except (InsufficientPrivilege, UniqueViolation, InvalidParameterValue, InvalidTextRepresentation) as exc:
        raise_db(exc)
    return {'cidr': payload.cidr}


@router.delete('/api/v1/platform/allowlist/{cidr:path}')
def remove_allowlist(cidr: str, request: Request, context=Depends(manager_context)):
    conn, caller, _claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    require_manager_network(conn, request)
    try:
        db.one(conn, 'SELECT platform_remove_allowlist(%s)', (cidr,))
    except (InsufficientPrivilege, InvalidParameterValue, InvalidTextRepresentation) as exc:
        raise_db(exc)
    return {'deleted': True}


@router.get('/api/v1/platform/console-base')
def get_console(context=Depends(manager_context)):
    conn, _caller, _claims = context
    row = db.one(conn, 'SELECT platform_get_setting(%s) AS base', ('tenant_console_base',))
    base = (row or {}).get('base') or 'http://127.0.0.1:5173'
    return {'base': base, 'example': console_url(base, 'demo-a')}


@router.put('/api/v1/platform/console-base')
def put_console(payload: ConsoleInput, context=Depends(manager_context)):
    conn, caller, _claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    base = payload.base.strip()
    if not base.startswith(('http://', 'https://')) or ' ' in base:
        raise HTTPException(422, 'Console address must start with http:// or https://')
    try:
        db.one(conn, 'SELECT platform_set_setting(%s,%s)', ('tenant_console_base', base))
    except (InsufficientPrivilege, InvalidParameterValue) as exc:
        raise_db(exc)
    return {'base': base, 'example': console_url(base, 'demo-a')}


@router.get('/api/v1/platform/tenant-managers')
def tenant_managers(context=Depends(manager_context)):
    conn, _caller, _claims = context
    base = db.one(conn, 'SELECT platform_get_setting(%s) AS base', ('tenant_console_base',))
    root = (base or {}).get('base') or 'http://127.0.0.1:5173'
    rows = []
    for row in db.all_rows(conn, 'SELECT * FROM platform_list_tenant_managers()'):
        rows.append({**row, 'console_url': console_url(root, row['slug'])})
    return {'managers': rows, 'base': root}


@router.post('/api/v1/platform/tenant-managers', status_code=201)
def create_tenant_manager(payload: TenantManagerInput, context=Depends(manager_context)):
    _conn, caller, claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    password = issue_password()
    try:
        subject = create_user(payload.username, payload.email, password, 'tenant')
    except AccountUnavailable as exc:
        raise HTTPException(503, 'OIDC admin is not configured') from exc
    except AccountExists as exc:
        raise HTTPException(409, 'That username already exists') from exc
    except AccountRejected as exc:
        raise HTTPException(502, 'OIDC admin rejected the account') from exc
    try:
        with db.transaction(subject=claims['sub']) as conn:
            db.one(conn, 'SELECT platform_save_tenant_manager(%s,%s,%s,%s)',
                   (payload.tenant_id, subject, payload.username, payload.email))
    except (InsufficientPrivilege, UniqueViolation, InvalidParameterValue, CheckViolation,
            ForeignKeyViolation) as exc:
        abandon(subject)
        raise_db(exc)
    return {'subject': subject, 'tenant_id': payload.tenant_id,
            **publish(payload.email, payload.username, password, 'tenant')}


@router.post('/api/v1/platform/tenant-managers/{subject}/status')
def tenant_manager_status(subject: str, payload: StatusInput, context=Depends(manager_context)):
    conn, caller, claims = context
    if payload.status not in (1, 2, 3, -1):
        raise HTTPException(422, 'Status must be active, inactive, blocked, or deleted')
    if caller == 2 and payload.status == -1:
        raise HTTPException(403, 'A platform operator cannot delete a tenant manager')
    row = next((item for item in db.all_rows(conn, 'SELECT * FROM platform_list_tenant_managers()')
                if item['subject'] == subject), None)
    if not row:
        raise HTTPException(404, 'Tenant manager not found')
    try:
        db.one(conn, 'SELECT platform_queue_manager(%s,%s,NULL,NULL,%s) AS operation_id',
               (row['tenant_id'], subject, payload.status))
    except (InsufficientPrivilege, InvalidParameterValue) as exc:
        raise_db(exc)
    sign_in_updated = True
    try:
        set_enabled(subject, payload.status == 1)
    except (AccountUnavailable, AccountRejected):
        sign_in_updated = False
    return {'subject': subject, 'status': payload.status, 'sign_in_updated': sign_in_updated}


@router.post('/api/v1/platform/tenants/provision', status_code=201)
def provision_tenant(payload: ProvisionInput, context=Depends(manager_context)):
    _conn, caller, claims = context
    if caller != 1:
        raise HTTPException(403, 'Platform Manager required')
    password = issue_password()
    try:
        subject = create_user(payload.username, payload.email, password, 'tenant')
    except AccountUnavailable as exc:
        raise HTTPException(503, 'OIDC admin is not configured') from exc
    except AccountExists as exc:
        raise HTTPException(409, 'That username already exists') from exc
    except AccountRejected as exc:
        raise HTTPException(502, 'OIDC admin rejected the account') from exc
    try:
        with db.transaction(subject=claims['sub']) as conn:
            created = db.one(conn, 'SELECT * FROM platform_create_tenant(%s,%s,%s,%s,%s)',
                             (payload.slug, payload.plan_code, payload.plan_version,
                              payload.site_name, subject))
            db.one(conn, 'SELECT platform_save_tenant_manager(%s,%s,%s,%s)',
                   (created['id'], subject, payload.username, payload.email))
    except (InsufficientPrivilege, UniqueViolation, InvalidParameterValue, CheckViolation,
            ForeignKeyViolation) as exc:
        abandon(subject)
        raise_db(exc)
    return {'tenant_id': created['id'], 'operation_id': created['operation_id'], 'subject': subject,
            **publish(payload.email, payload.username, password, 'tenant')}
