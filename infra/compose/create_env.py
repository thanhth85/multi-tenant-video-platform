"""Create local demo secrets without overwriting an existing .env file."""
from pathlib import Path
import secrets
import sys

root = Path(__file__).resolve().parents[2]
target = root / '.env'
template = (root / '.env.example').read_text(encoding='utf-8')
keys = {
    'COMMON_PG_ADMIN_PASSWORD', 'TENANT_PG_ADMIN_PASSWORD',
    'DB_DISPATCHER_PASSWORD', 'DB_PROVISIONER_PASSWORD', 'PROVISION_SECRET',
    'DB_PLATFORM_PASSWORD', 'DB_TENANT_PASSWORD',
    'DB_MEDIA_PASSWORD', 'DB_WORKER_PASSWORD', 'KC_ADMIN_PASSWORD',
    'MEDIA_PUBLISH_SECRET', 'GATEWAY_SECRET', 'METER_WRITE_SECRET',
    'ROUTE_SIGNING_SECRET', 'OBJECT_ACCESS_KEY', 'OBJECT_SECRET_KEY'}
lines = [f'{key}={secrets.token_hex(24)}' if key in keys else line
    for line in template.splitlines() for key in [line.partition('=')[0]]]
if sys.argv[1:] == ['--upgrade'] and target.exists():
    existing = target.read_text(encoding='utf-8')
    present = {line.partition('=')[0] for line in existing.splitlines()}
    missing = [line for line in lines if line.partition('=')[0] in keys
               and line.partition('=')[0] not in present]
    if missing:
        with target.open('a',encoding='utf-8') as output:
            output.write(('' if existing.endswith('\n') else '\n')+'\n'.join(missing)+'\n')
    print(f'Added {len(missing)} missing secrets to {target}; existing values were kept.')
elif not sys.argv[1:]:
    with target.open('x', encoding='utf-8') as output:
        output.write('\n'.join(lines) + '\n')
    print(f'Created {target}; keep it private and out of version control.')
else:
    raise SystemExit('Use without arguments for a new .env or --upgrade for an existing one')
