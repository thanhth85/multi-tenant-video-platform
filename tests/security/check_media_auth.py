"""Exercise the HTTP callback with two real OIDC identities after Compose starts."""
import os
import httpx
base=os.environ.get('API_BASE','http://127.0.0.1:8000')
a='11111111-1111-4111-8111-111111111111'
b='22222222-2222-4222-8222-222222222222'
alice=os.environ['ALICE_TOKEN'];bob=os.environ['BOB_TOKEN']
viewer=os.environ['VIEWER_TOKEN']
site_manager=os.environ['SITE_MANAGER_TOKEN']
path=f't/{a}/demo1'
def auth(token,path):
    return httpx.post(base+'/internal/mediamtx/auth',json={'action':'read',
        'protocol':'webrtc','path':path,'token':token},timeout=10)
assert auth(alice,path).status_code==200
assert auth(bob,path).status_code==403
assert auth(alice,f't/{b}/demo1').status_code==403
assert auth('',path).status_code==401
assert auth(viewer,f't/{a}/restricted').status_code==403
assert auth(site_manager,f't/{a}/demo1').status_code==403
print('Media callback tenant and path isolation: PASS')
