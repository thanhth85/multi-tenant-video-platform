"""Live end-to-end provisioning; creates one disposable tenant in the demo stack."""
import os
import time
from uuid import uuid4
import httpx

platform=httpx.Client(base_url=os.getenv('PLATFORM_API','http://127.0.0.1:8001'),timeout=10,
                      headers={'Authorization':'Bearer '+os.environ['PLATFORM_TOKEN']})
tenant=httpx.Client(base_url=os.getenv('TENANT_API','http://127.0.0.1:8002'),timeout=10,
                    headers={'Authorization':'Bearer '+os.environ['MANAGER_TOKEN']})
slug='test-'+uuid4().hex[:10]
created=platform.post('/api/v1/platform/tenants',json={'slug':slug,'plan_code':'standard','plan_version':1,
    'site_name':'First site','manager_subject':os.environ['MANAGER_SUBJECT']})
assert created.status_code==202,created.text
body=created.json()
assert body['status']=='provisioning' and body['operation_id']
def wait_active(operation_id):
    for _ in range(30):
        operation=platform.get('/api/v1/platform/operations/'+str(operation_id))
        assert operation.status_code==200,operation.text
        if operation.json()['status']=='active':return
        assert operation.json()['status']!='failed',operation.text
        time.sleep(2)
    raise AssertionError('Provisioning exceeded 60 seconds')

wait_active(body['operation_id'])
second=platform.post('/api/v1/platform/tenants/'+str(body['id'])+'/site-managers',
    json={'site_name':'Second site','manager_subject':os.environ['MANAGER_SUBJECT']})
assert second.status_code==202,second.text
wait_active(second.json()['operation_id'])
me=tenant.get('/api/v1/tenant/me');assert me.status_code==200,me.text
assert any(str(t['tenant_id'])==str(body['id']) for t in me.json()['tenants']),me.text
sites=tenant.get('/api/v1/tenants/'+str(body['id'])+'/sites');assert sites.status_code==200,sites.text
assert {'First site','Second site'} <= {s['name'] for s in sites.json()['sites']},sites.text
print('CommonDB outbox -> TenantDB activation -> Manager site access: PASS',body['id'])
