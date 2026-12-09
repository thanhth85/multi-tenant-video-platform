"""Offline checks for independent DB boundaries and private idempotent delivery."""
from pathlib import Path
from contextlib import contextmanager
from uuid import uuid4
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import httpx
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.workers.tenant_inbox.app import app
from backend.workers import common_outbox as dispatch
from backend.shared.config import settings

root=Path(__file__).resolve().parents[2]
common=(root/'database/commondb/schema.sql').read_text()
tenant=(root/'database/tenantdb/schema.sql').read_text()
functions=(root/'database/commondb/functions.sql').read_text()
compose=(root/'infra/compose/compose.yaml').read_text()
assert 'CREATE TABLE IF NOT EXISTS cameras' not in common
assert 'CREATE TABLE IF NOT EXISTS platform_users' not in tenant
assert 'public.cameras' not in functions
assert 'platform_outbox' in functions and 'provision_inbox' in tenant
assert '@common-postgres:5432/common' in compose and '@tenant-postgres:5432/tenant' in compose
assert 'postgres:5432/orbro' not in compose
client=TestClient(app)
assert client.post('/internal/provision',json={}).status_code==401
with patch.object(settings,'PROVISION_SECRET','test-secret'):
    assert client.post('/internal/provision',headers={'X-Provision-Secret':'wrong'},json={}).status_code==401
    assert client.post('/internal/provision',headers={'X-Provision-Secret':'test-secret'},json={}).status_code==422

@contextmanager
def no_db(**_kwargs):
    yield object()

payload={'tenant_id':str(uuid4()),'slug':'test-tenant','plan_code':'standard',
  'plan_version':1,'site_id':str(uuid4()),'site_name':'First',
  'manager_subject':'oidc-subject','source_version':1,'camera_limit':1000,
  'max_retention_days':30,'hot_included_tb':'10','monthly_usd':'4000'}
with patch.object(settings,'PROVISION_SECRET','test-secret'), \
     patch('backend.workers.tenant_inbox.app.db.transaction',no_db), \
     patch('backend.workers.tenant_inbox.app.db.one',return_value={'applied':True}) as query:
    response=client.post('/internal/provision',headers={'X-Provision-Secret':'test-secret'},
       json={'event_id':str(uuid4()),'kind':'site.provision','payload':payload})
    assert response.status_code==200 and response.json()=={'applied':True}
    assert 'tenant_apply_provision' in query.call_args.args[1]

event={'id':'11111111-1111-4111-8111-111111111111','operation_id':'22222222-2222-4222-8222-222222222222',
       'kind':'site.provision','payload':{'tenant_id':'33333333-3333-4333-8333-333333333333'},'attempts':0}
class Response:
    def raise_for_status(self):pass
class FakeHTTP:
    def __init__(self):self.posts=[]
    def post(self,url,**kwargs):self.posts.append((url,kwargs));return Response()
http=FakeHTTP()
with patch.object(dispatch,'claim',return_value=event),patch.object(dispatch,'acknowledge') as ack:
    assert dispatch.dispatch_once(object(),http)
    ack.assert_called_once()
assert http.posts[0][1]['json']['event_id']==event['id']
assert http.posts[0][1]['json']['kind']=='site.provision'
assert http.posts[0][1]['headers']['X-Provision-Secret']==dispatch.SECRET
class FailedHTTP:
    def post(self,*args,**kwargs):
        raise httpx.ConnectError('offline')
with patch.object(dispatch,'claim',return_value=event),patch.object(dispatch,'fail') as retry:
    assert dispatch.dispatch_once(object(),FailedHTTP())
    retry.assert_called_once()
print('Separate ownership, private auth, outbox envelope and delivery: PASS')
