"""Offline checks for subscriptions, route cutoff, reconciliation, payments and OIDC admin."""
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import os
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.platform.api.v1 import platform
from backend.platform.infrastructure.oidc_admin.client import (
    AdminNotConfigured, IdentityAdmin, IdentityExists,
)
from backend.shared.auth import route_grant as routes
from backend.shared.config import settings
from backend.tenant.infrastructure.tenantdb.payments import conflicts
from backend.workers import common_outbox
from backend.workers.reconciliation.compare import compare_row
from backend.workers.tenant_inbox.app import ProvisionEvent, app as inbox

issued = datetime(2026, 1, 2, tzinfo=timezone.utc).timestamp()
assert routes.token_revoked({'iat': issued}, None) is False
assert routes.token_revoked({'iat': issued}, datetime(2026, 1, 3, tzinfo=timezone.utc)) is True
assert routes.token_revoked({'iat': issued}, datetime(2026, 1, 1)) is False

assert compare_row(10, 4, 10, 4, 4) == []
kinds = {item['kind'] for item in compare_row(11, 4, 10, 4, 9)}
assert kinds == {'hot_bytes', 'recording_bytes'}

assert conflicts({'invoice_id': 'a', 'amount_usd': '2.00', 'method': 'ledger'}, 'b', '2.00', 'ledger')
assert not conflicts({'invoice_id': 'a', 'amount_usd': '2.00', 'method': 'external'}, 'a', '2', 'external')

class Transport:
    def post(self, url, data=None, json=None, headers=None):
        self.url = url
        self.body = json
        self.headers = headers
        if url.endswith('/token'):
            return type('R', (), {'status_code': 200, 'json': lambda self: {'access_token': 't'}, 'headers': {}})()
        return type('R', (), {'status_code': 201, 'json': lambda self: {},
                              'headers': {'location': 'http://idp/admin/realms/demo/users/subject-1'}})()

os.environ['OIDC_ADMIN_BASE_URL'] = 'http://idp'
os.environ['OIDC_ADMIN_REALM'] = 'demo'
os.environ['OIDC_ADMIN_USERNAME'] = 'admin'
os.environ['OIDC_ADMIN_PASSWORD'] = 'secret'
transport = Transport()
created = IdentityAdmin(transport).create_login('ada', None, 'temporary-pass')
assert created == {'subject': 'subject-1', 'username': 'ada'}
assert transport.body['credentials'][0]['temporary'] is True
os.environ.pop('OIDC_ADMIN_PASSWORD')
try:
    IdentityAdmin(transport).create_login('ada', None, 'temporary-pass')
except AdminNotConfigured:
    pass
else:
    raise AssertionError('OIDC admin ran without a password')
os.environ['OIDC_ADMIN_PASSWORD'] = 'secret'

try:
    platform.create_identity(platform.IdentityInput(username='ada', temporary_password='temporary-pass'),
                             context=(object(), 2))
except HTTPException as exc:
    assert exc.status_code == 403
else:
    raise AssertionError('Operator created an identity')
with patch.object(platform.identity_admin, 'create_login', side_effect=AdminNotConfigured):
    try:
        platform.create_identity(platform.IdentityInput(username='ada', temporary_password='temporary-pass'),
                                 context=(object(), 1))
    except HTTPException as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError('Missing OIDC admin was accepted')
with patch.object(platform.identity_admin, 'create_login', side_effect=IdentityExists):
    try:
        platform.create_identity(platform.IdentityInput(username='ada', temporary_password='temporary-pass'),
                                 context=(object(), 1))
    except HTTPException as exc:
        assert exc.status_code == 409
    else:
        raise AssertionError('Duplicate identity was accepted')

paths = {route.path for route in platform.router.routes}
assert '/api/v1/platform/tenants/{tenant_id}/subscription' in paths
assert '/api/v1/platform/plans' in paths
assert '/api/v1/platform/identities' in paths

class Conn:
    def __init__(self):
        self.sql = []
    def transaction(self):
        return nullcontext()
    def execute(self, sql, args=None):
        self.sql.append(sql)

conn = Conn()
common_outbox.acknowledge(conn, {'id': '1', 'operation_id': '2', 'kind': 'subscription.change',
                                  'payload': {'tenant_id': '3'}, 'attempts': 0})
joined = '\n'.join(conn.sql)
assert 'platform_operations' in joined and 'UPDATE sites' not in joined

saved = {key: os.environ.get(key) for key in ('APP_ENV', 'DATABASE_URL', 'OIDC_ISSUER', 'OIDC_JWKS_URL',
                                              'OIDC_AUDIENCE', 'OIDC_CLIENT_ID')}
try:
    os.environ['APP_ENV'] = 'stage'
    for key in ('DATABASE_URL', 'OIDC_ISSUER', 'OIDC_JWKS_URL', 'OIDC_AUDIENCE', 'OIDC_CLIENT_ID'):
        os.environ.pop(key, None)
    try:
        settings.validate('platform-api')
    except RuntimeError as exc:
        assert 'missing environment variables' in str(exc)
    else:
        raise AssertionError('stage platform-api started without configuration')
    os.environ.update({'DATABASE_URL': 'postgresql://db/common', 'OIDC_ISSUER': 'http://localhost:8080/realms/demo',
                       'OIDC_JWKS_URL': 'https://idp.example/certs', 'OIDC_AUDIENCE': 'platform-api',
                       'OIDC_CLIENT_ID': 'platform-web'})
    try:
        settings.validate('platform-api')
    except RuntimeError as exc:
        assert 'local address' in str(exc)
    else:
        raise AssertionError('stage accepted a local issuer')
finally:
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

client = TestClient(inbox)
payload = {'tenant_id': str(uuid4()), 'plan_code': 'standard', 'plan_version': 2, 'source_version': 4,
           'camera_limit': 10, 'max_retention_days': 14, 'hot_included_tb': '1', 'monthly_usd': '20'}
with patch.object(settings, 'PROVISION_SECRET', 'test-secret'):
    rejected = client.post('/internal/provision', headers={'X-Provision-Secret': 'test-secret'},
                           json={'event_id': str(uuid4()), 'kind': 'subscription.change',
                                 'payload': {'tenant_id': payload['tenant_id']}})
    assert rejected.status_code == 422
    event = ProvisionEvent.model_validate({'event_id': str(uuid4()), 'kind': 'subscription.change', 'payload': payload})
    assert event.kind == 'subscription.change'
print('Subscriptions, route cutoff, reconciliation, payments and OIDC admin: PASS')
