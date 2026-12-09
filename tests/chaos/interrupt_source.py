"""Stop the private fixture source for 15 seconds and assert gateway recovery."""
import os,subprocess,time
import httpx
ROOT=__import__('pathlib').Path(__file__).resolve().parents[2]
TENANT='11111111-1111-4111-8111-111111111111';CAMERA='10000000-0000-4000-8000-000000000005'
BASE=os.environ.get('API_BASE','http://127.0.0.1:8002')
TOKEN=os.environ['ALICE_TOKEN']
COMPOSE=['docker','compose','--env-file',str(ROOT/'.env'),'-f',str(ROOT/'infra/compose/compose.yaml')]
def events():
    r=httpx.get(f'{BASE}/api/v1/tenants/{TENANT}/cameras/{CAMERA}/events',
        headers={'Authorization':f'Bearer {TOKEN}'},timeout=10);r.raise_for_status();return r.json()['events']
def wait_for(status,after,seconds=90):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        matches=[e for e in events() if e['status']==status and e['id']>after]
        if matches:return matches[0]['id']
        time.sleep(2)
    raise AssertionError(f'{status} did not occur after event {after}')
prior=max((e['id'] for e in events()),default=0)
try:
    subprocess.run(COMPOSE+['stop','source-publisher'],check=True)
    wait_for('disconnected',prior)
    time.sleep(15)
finally:
    subprocess.run(COMPOSE+['start','source-publisher'],check=True)
wait_for('connected',prior)
print('Source interruption, state transition and recovery: PASS')
