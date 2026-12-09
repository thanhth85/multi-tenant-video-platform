"""Offline auth and billing checks; database isolation requires security/check_rls.py."""
from contextlib import contextmanager
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from fastapi import HTTPException
from backend.shared.config import settings
from backend.tenant.app import app
from backend.media.app import app as media_app
from backend.shared.auth import route_grant as routes
from backend.tenant.domain.pricing import replay_invoice, simulate
from backend.shared.auth.oidc import verify_access_token
from backend.tenant.api.v1.dependencies import tenant_context, TenantContext
import backend.shared.auth.oidc as security

plan={'code':'standard','version':1,'camera_limit':1000,
      'max_retention_days':30,'hot_included_tb':10,'monthly_usd':4000}
result=simulate(plan,1,2,7,'continuous',0.15)
assert result['hot_tb']=='0.151' and result['monthly_usd_estimate']=='4000.00'
try:simulate(plan,1,2,31,'continuous',1)
except ValueError:pass
else:raise AssertionError('Retention above entitlement was accepted')
start=datetime(2026,12,1,tzinfo=timezone.utc)
events=[{'occurred_at':start,'event_key':'a','hot_delta_bytes':15*10**12,
         'archive_delta_bytes':0,'egress_bytes':10**12}]
assert replay_invoice(plan,'2026-12',events)['monthly_usd_preview']=='4320.00'
assert replay_invoice(plan,'2026-12',list(reversed(events)))==replay_invoice(plan,'2026-12',events)

private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
now=datetime.now(timezone.utc)
claims={'sub':'alice','iss':settings.OIDC_ISSUER,'aud':settings.OIDC_AUDIENCE,
        'exp':now+timedelta(minutes=5),'iat':now}
fake_jwks=SimpleNamespace(get_signing_key_from_jwt=lambda _token:SimpleNamespace(key=private.public_key()))
with patch.object(security,'_jwks_client',fake_jwks):
    good=jwt.encode(claims,private,algorithm='RS256')
    assert verify_access_token(good)['sub']=='alice'
    for changes in ({'aud':'wrong-api'},{'exp':now-timedelta(seconds=1)}):
        bad=jwt.encode({**claims,**changes},private,algorithm='RS256')
        try:verify_access_token(bad)
        except Exception as exc:assert exc.status_code==401
        else:raise AssertionError('Invalid OIDC claims accepted')

tenant='11111111-1111-4111-8111-111111111111'
path=f't/{tenant}/demo1'
@contextmanager
def fake_transaction(subject=None,tenant_id=None):
    yield SimpleNamespace(subject=subject,tenant_id=str(tenant_id))

def fake_one(conn,query,args=()):
    if 'tenant_memberships' in query:
        return {'role':3} if conn.subject=='alice' and conn.tenant_id==tenant else None
    if 'tenant_can_access_site' in query:
        return {'allowed':conn.subject=='alice'}
    if 'FROM cameras' in query:
        return {'id':'demo','site_id':'20000000-0000-4000-8000-000000000001'} if conn.tenant_id==tenant and args[-1]==path else None
    if 'FROM publisher_credentials' in query:
        return {'secret_hash':sha256(b'publisher-secret').digest()} if conn.tenant_id==tenant else None
    if 'FROM gateway_agents' in query:
        return {'id':'gateway'} if conn.tenant_id==tenant and args[-1]==sha256(b'gateway-secret').digest() else None
    if 'route_cutoffs' in query:return None
    raise AssertionError(query)

client=TestClient(app)
media_client=TestClient(media_app)
assert client.get(f'/api/v1/tenants/{tenant}/cameras').status_code==401
def fake_verify(token):
    if not token:raise HTTPException(401,'Missing token')
    return {'sub':token,'exp':int((now+timedelta(minutes=5)).timestamp())}
with patch('backend.media.api.mediamtx_auth.db.transaction',fake_transaction),\
     patch('backend.media.api.mediamtx_auth.db.one',fake_one),\
     patch('backend.media.api.mediamtx_auth.verify_access_token',side_effect=fake_verify),\
     patch.object(settings,'METER_WRITE_SECRET','meter-secret'):
    base={'path':path,'protocol':'webrtc','action':'read'}
    assert media_client.post('/internal/mediamtx/auth',json=base).status_code==401
    assert media_client.post('/internal/mediamtx/auth',json={**base,'token':'alice'}).status_code==200
    assert media_client.post('/internal/mediamtx/auth',json={**base,'token':'bob'}).status_code==403
    assert media_client.post('/internal/mediamtx/auth',json={**base,'token':'alice','path':path+'-other'}).status_code==403
    with patch.object(settings,'ROUTE_SIGNING_SECRET','route-secret-test-at-least-32-characters'):
        grant=routes.issue(tenant,'demo',path,'alice')
        assert media_client.post('/internal/mediamtx/auth',json={**base,'token':grant}).status_code==200
        assert media_client.post('/internal/mediamtx/auth',json={**base,'token':grant,'path':path+'-other'}).status_code==403
    publish={'path':path,'protocol':'rtsp','action':'publish','user':'publisher'}
    assert media_client.post('/internal/mediamtx/auth',json={**publish,'password':'bad'}).status_code==401
    allowed=media_client.post('/internal/mediamtx/auth',json={**publish,'password':'publisher-secret'})
    assert allowed.status_code==200 and allowed.json()['expireAt'].endswith('Z')
    gateway={**publish,'user':'gw_30000000-0000-4000-8000-000000000001'}
    assert media_client.post('/internal/mediamtx/auth',json={**gateway,'password':'gateway-secret'}).status_code==200
    assert media_client.post('/internal/mediamtx/auth',json={**gateway,'password':'wrong'}).status_code==401
    assert media_client.post('/internal/mediamtx/auth',json={**publish,'action':'api','password':'publisher-secret'}).status_code==403
    app.dependency_overrides[security.principal]=lambda:{'sub':'alice'}
    try:
        assert client.get('/api/v1/tenants/22222222-2222-4222-8222-222222222222/summary').status_code==404
    finally:
        app.dependency_overrides.clear()
issued=[]
connection=SimpleNamespace(execute=lambda query,args:issued.append((query,args)))
camera_id='10000000-0000-4000-8000-000000000001'
credential_url=f'/api/v1/tenants/{tenant}/cameras/{camera_id}/publisher-credential'
with patch('backend.tenant.api.v1.cameras.db.one',return_value={'stream_path':path}):
    app.dependency_overrides[tenant_context]=lambda:TenantContext(connection,tenant,'alice','viewer')
    assert client.post(credential_url).status_code==403
    app.dependency_overrides[tenant_context]=lambda:TenantContext(connection,tenant,'alice','manager')
    response=client.post(credential_url)
    assert response.status_code==200 and response.headers['cache-control']=='no-store'
    assert response.json()['stream_path']==path
    assert any(args[-1]==sha256(response.json()['password'].encode()).digest()
               for _,args in issued)
    app.dependency_overrides.clear()
print('OIDC audience/expiry, tenant media rights, publisher gate, plan quota and invoice replay: PASS')
