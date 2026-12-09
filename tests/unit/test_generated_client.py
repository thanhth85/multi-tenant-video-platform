"""The generated consoles call /api/v1 and stay on their own API."""
from pathlib import Path

root = Path(__file__).resolve().parents[2] / 'frontend' / 'src' / 'generated'
platform = (root / 'platform-client.ts').read_text(encoding='utf-8')
tenant = (root / 'tenant-client.ts').read_text(encoding='utf-8')
for name, text in (('platform', platform), ('tenant', tenant)):
    if '/api/v1/' not in text:
        raise SystemExit(f'{name} client has no versioned path')
    if ': unknown' in text or 'unknown;' in text:
        raise SystemExit(f'{name} client contains an unknown type')
if '/cameras' in platform or '/api/v1/tenants/' in platform:
    raise SystemExit('platform client references tenant camera routes')
if '/api/v1/platform/' in tenant:
    raise SystemExit('tenant client references platform routes')
for name in ('listPlatformPlans', 'changePlatformSubscription', 'createPlatformIdentity'):
    if name not in platform:
        raise SystemExit(f'platform client missing {name}')
for name in ('listReconciliationFindings', 'recordInvoicePayment', 'revokeCameraRoute'):
    if name not in tenant:
        raise SystemExit(f'tenant client missing {name}')
print('Generated OpenAPI clients: PASS')
