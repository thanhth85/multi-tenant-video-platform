"""Offline API ownership and shared error/validation contract."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fastapi.testclient import TestClient
from backend.platform.app import app as platform_app
from backend.tenant.app import app as tenant_app
from backend.media.app import app as media_app
from backend.platform.api.platform import platform_context

platform=TestClient(platform_app)
tenant=TestClient(tenant_app)
media=TestClient(media_app)
for client in (platform,tenant,media):
    assert client.get('/healthz').json()=={'status':'ok'}
    assert client.get('/healthz').headers.get('x-request-id')

assert platform.get('/api/platform/config').json()['audience'] in ('platform-api','tenant-api')
assert tenant.get('/api/tenant/config').json()['client_id'] in ('tenant-web','platform-web')
assert platform.get('/api/platform/me').status_code==401
assert tenant.get('/api/tenant/me').status_code==401
assert tenant.get('/api/platform/overview').status_code==404
assert platform.get('/api/tenants/11111111-1111-4111-8111-111111111111/cameras').status_code==404
assert platform.get('/internal/mediamtx/auth').status_code==404
assert tenant.post('/internal/mediamtx/auth',json={}).status_code==404
assert media.get('/api/platform/overview').status_code==404
assert media.get('/api/tenants/11111111-1111-4111-8111-111111111111/cameras').status_code==404
denied=media.post('/internal/mediamtx/auth',
    json={'path':'other/stream','action':'read','protocol':'webrtc'})
assert denied.status_code==403 and denied.json()['error']['code']=='http_error'
platform_app.dependency_overrides[platform_context]=lambda:(object(),1)
try:
    invalid=platform.post('/api/platform/tenants',json={'slug':'BAD','unrecognized':True})
    assert invalid.status_code==422
    assert invalid.json()['error']['code']=='validation_error'
    assert any(item['field'].startswith('body.') for item in invalid.json()['error']['fields'])
finally:
    platform_app.dependency_overrides.clear()
print('Separate API ownership, request ID, error shape and strict validation: PASS')
