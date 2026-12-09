"""Wait for one site-gateway segment and compare served bytes to its manifest."""
import hashlib,os,time
import httpx
BASE=os.environ.get('API_BASE','http://127.0.0.1:8002')
A='11111111-1111-4111-8111-111111111111'
CAMERA='10000000-0000-4000-8000-000000000005'
alice=os.environ['ALICE_TOKEN'];bob=os.environ['BOB_TOKEN']
client=httpx.Client(base_url=BASE,timeout=30)
def get(path,token):return client.get(path,headers={'Authorization':f'Bearer {token}'})
listing=f'/api/v1/tenants/{A}/recordings?camera_id={CAMERA}&limit=1'
end=time.monotonic()+120
while True:
    result=get(listing,alice);result.raise_for_status()
    items=result.json()['recordings']
    if items:break
    if time.monotonic()>end:raise AssertionError('No committed site recording in 120 seconds')
    time.sleep(3)
r=items[0]
content=f'/api/v1/tenants/{A}/recordings/{r["id"]}/content'
assert get(content,bob).status_code in (403,404)
response=get(content,alice);response.raise_for_status()
assert len(response.content)==r['size_bytes']
assert hashlib.sha256(response.content).hexdigest()==r['sha256']
partial=client.get(content,headers={'Authorization':f'Bearer {alice}','Range':'bytes=0-99'})
assert partial.status_code==206 and partial.content==response.content[:100]
usage=get(f'/api/v1/tenants/{A}/usage',alice);usage.raise_for_status()
assert usage.json()['hot_bytes']>=r['size_bytes']
print('Tenant recording, checksum, byte range, cross-tenant denial and usage: PASS')
