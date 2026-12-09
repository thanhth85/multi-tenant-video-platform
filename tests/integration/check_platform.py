"""Run after Compose is up; ALICE_TOKEN and BOB_TOKEN are obtained from Keycloak."""
import os,time
import httpx
BASE=os.environ.get('API_BASE','http://127.0.0.1:8002')
A='11111111-1111-4111-8111-111111111111';B='22222222-2222-4222-8222-222222222222'
C='10000000-0000-4000-8000-000000000005'
alice=os.environ['ALICE_TOKEN'];bob=os.environ['BOB_TOKEN']
client=httpx.Client(base_url=BASE,timeout=10)
def get(path,token):return client.get(path,headers={'Authorization':f'Bearer {token}'})
for path in (f'/api/v1/tenants/{A}/cameras',f'/api/v1/tenants/{A}/recordings',
             f'/api/v1/tenants/{A}/alerts',f'/api/v1/tenants/{A}/invoices'):
    assert get(path,bob).status_code in (403,404),path
assert get(f'/api/v1/tenants/{A}/sites',alice).status_code==200
assert get(f'/api/v1/tenants/{A}/cameras/{C}/events',alice).status_code==200
route=get(f'/api/v1/tenants/{A}/cameras/{C}/route',alice)
assert route.status_code==200,route.text
assert route.json()['whep_url'].endswith('/edge1/whep')
assert get(f'/api/v1/tenants/{B}/cameras/{C}/route',bob).status_code==404
print('Cross-tenant API and scoped media route: PASS')
