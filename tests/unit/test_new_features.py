"""Offline checks for subscriptions, route cutoff, reconciliation and payments."""
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import os
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi.testclient import TestClient

from backend.platform.api.v1 import platform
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

paths = {route.path for route in platform.router.routes}
assert '/api/v1/platform/tenants/{tenant_id}/subscription' in paths
assert '/api/v1/platform/plans' in paths
assert '/api/v1/platform/identities' not in paths
assert '/api/v1/platform/operators' not in {route.path for route in platform.router.routes if 'POST' in getattr(route, 'methods', set())}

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
print('Subscriptions, route cutoff, reconciliation and payments: PASS')
