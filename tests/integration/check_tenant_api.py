"""Live cross-tenant API check; supply tokens from separate OIDC logins."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

base = os.environ.get('API_BASE', 'http://127.0.0.1:8002').rstrip('/')
alice = os.environ['ALICE_TOKEN']
bob = os.environ['BOB_TOKEN']
a = '11111111-1111-4111-8111-111111111111'
b = '22222222-2222-4222-8222-222222222222'


def get(path, token):
    request = Request(base + path, headers={'Authorization': 'Bearer ' + token})
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        return exc.code, None


for token, own, foreign in ((alice, a, b), (bob, b, a)):
    status, data = get(f'/api/v1/tenants/{own}/summary', token)
    assert status == 200 and data['tenant_id'] == own, (status, data)
    for suffix in ('summary', 'cameras', 'sites', 'recordings', 'alerts', 'invoices', 'audit',
                   'policy', 'usage', 'invoice-preview?month=2026-12'):
        status, _ = get(f'/api/v1/tenants/{foreign}/{suffix}', token)
        assert status == 404, (foreign, suffix, status)
print('Tenant API authorization in both directions: PASS')
