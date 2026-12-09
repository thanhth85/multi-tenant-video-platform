"""Live OIDC tokens from each console; check both audience and DB site boundaries."""
import os
import httpx

PLATFORM=os.environ.get('PLATFORM_API_BASE','http://127.0.0.1:8001')
TENANT=os.environ.get('TENANT_API_BASE','http://127.0.0.1:8002')
A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
FILE='10000000-0000-4000-8000-000000000001'
RESTRICTED='10000000-0000-4000-8000-000000000006'
client=httpx.Client(timeout=10)
def get(base,path,role):
    return client.get(base+path,headers={'Authorization':'Bearer '+os.environ[role+'_TOKEN']})

manager=get(PLATFORM,'/api/v1/platform/overview','PLATFORM')
assert manager.status_code==200 and manager.json()['tenant_count']>=2, manager.text
operator=get(PLATFORM,'/api/v1/platform/tenants','PLATFORM_OPERATOR')
assert operator.status_code==200 and {x['slug'] for x in operator.json()['tenants']}=={'demo-a'},operator.text
assert get(PLATFORM,'/api/v1/platform/operators','PLATFORM_OPERATOR').status_code==403
assert get(PLATFORM,'/api/v1/platform/operators','PLATFORM').status_code==200
for role in ('ALICE','BOB','OPERATOR','VIEWER','BILLING','SITE_MANAGER'):
    assert get(PLATFORM,'/api/v1/platform/overview',role).status_code==401,role
assert get(TENANT,f'/api/v1/tenants/{A}/cameras','PLATFORM').status_code==401
assert get(TENANT,f'/api/v1/tenants/{A}/cameras','PLATFORM_OPERATOR').status_code==401
for role in ('ALICE','OPERATOR','VIEWER','BILLING','SITE_MANAGER'):
    assert get(TENANT,f'/api/v1/tenants/{B}/summary',role).status_code==404,role
assert get(TENANT,f'/api/v1/tenants/{A}/cameras/{FILE}/route','SITE_MANAGER').status_code==404
assert get(TENANT,f'/api/v1/tenants/{A}/cameras/{RESTRICTED}/route','VIEWER').status_code==404
assert get(TENANT,f'/api/v1/tenants/{A}/cameras/{RESTRICTED}/route','ALICE').status_code in (200,503)
visible=get(TENANT,f'/api/v1/tenants/{A}/cameras','SITE_MANAGER')
assert visible.status_code==200 and {x['id'] for x in visible.json()['cameras']}=={RESTRICTED}
assert get(TENANT,f'/api/v1/tenants/{A}/invoices','SITE_MANAGER').status_code==403
assert get(TENANT,f'/api/v1/tenants/{A}/invoices','BILLING').status_code==200
assert get(TENANT,f'/api/v1/tenants/{A}/cameras','BILLING').status_code==403
assert get(TENANT,f'/api/v1/tenants/{A}/usage','BILLING').status_code==200
client.close()
print('Audience isolation, operator tenant grants, site media and invoice scope: PASS')
