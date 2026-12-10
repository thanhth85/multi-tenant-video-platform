"""Process configuration.

Stage and product passwords and signing keys are loaded from a `.env` file on the
server (`MTVP_ENV_FILE`, typically `/etc/mtvp/stage.env` or `/etc/mtvp/product.env`).
That file is not part of the image and is not committed.
"""
import os
from pathlib import Path


def load_server_env():
    path = os.environ.get('MTVP_ENV_FILE')
    if not path:
        return
    file = Path(path)
    if not file.is_file():
        raise RuntimeError(f'MTVP_ENV_FILE does not exist: {path}')
    for raw in file.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_server_env()

DATABASE_URL = os.environ.get('DATABASE_URL', '')
REDIS_URL = os.environ.get('REDIS_URL', '')
ROUTE_SIGNING_SECRET = os.environ.get('ROUTE_SIGNING_SECRET', '')
OBJECT_ENDPOINT = os.environ.get('OBJECT_ENDPOINT', 'minio:9000')
OBJECT_PUBLIC_ENDPOINT = os.environ.get('OBJECT_PUBLIC_ENDPOINT', '127.0.0.1:9000')
OBJECT_ACCESS_KEY = os.environ.get('OBJECT_ACCESS_KEY', '')
OBJECT_SECRET_KEY = os.environ.get('OBJECT_SECRET_KEY', '')
OBJECT_BUCKET = os.environ.get('OBJECT_BUCKET', 'recordings')
OBJECT_SECURE = os.environ.get('OBJECT_SECURE', 'false').lower() in ('1', 'true', 'yes')
APP_ENV = os.environ.get('APP_ENV', 'dev')
OIDC_ISSUER = os.environ.get('OIDC_ISSUER', 'http://127.0.0.1:8080/realms/orbro-platform')
OIDC_JWKS_URL = os.environ.get('OIDC_JWKS_URL', 'http://keycloak:8080/realms/orbro-platform/protocol/openid-connect/certs')
OIDC_AUDIENCE = os.environ.get('OIDC_AUDIENCE', 'tenant-api')
OIDC_CLIENT_ID = os.environ.get('OIDC_CLIENT_ID', 'tenant-web')
METER_WRITE_SECRET = os.environ.get('METER_WRITE_SECRET', '')
PUBLIC_WHEP_BASE = os.environ.get('PUBLIC_WHEP_BASE', 'http://127.0.0.1:8889')
MTX_API = os.environ.get('MTX_API_URL', 'http://mediamtx:9997')
PROVISION_SECRET = os.environ.get('PROVISION_SECRET', '')


def validate(service: str) -> None:
    """Fail at startup in stage and product. Development keeps local defaults."""
    env = os.environ.get('APP_ENV', 'dev')
    if env not in ('stage', 'product'):
        return
    required = {
        'platform-api': ['DATABASE_URL', 'OIDC_ISSUER', 'OIDC_JWKS_URL', 'OIDC_AUDIENCE', 'OIDC_CLIENT_ID'],
        'tenant-api': ['DATABASE_URL', 'OIDC_ISSUER', 'OIDC_JWKS_URL', 'OIDC_AUDIENCE', 'OIDC_CLIENT_ID',
                       'ROUTE_SIGNING_SECRET', 'OBJECT_ACCESS_KEY', 'OBJECT_SECRET_KEY'],
        'media-api': ['DATABASE_URL', 'OIDC_ISSUER', 'OIDC_JWKS_URL', 'OIDC_AUDIENCE', 'OIDC_CLIENT_ID',
                      'ROUTE_SIGNING_SECRET', 'METER_WRITE_SECRET'],
        'tenant-inbox': ['DATABASE_URL', 'PROVISION_SECRET'],
        'common-outbox': ['DATABASE_URL', 'PROVISION_SECRET', 'TENANT_PROVISION_URL'],
        'report-projection': ['DATABASE_URL', 'PROVISION_SECRET', 'TENANT_PROVISION_URL'],
        'quota-alerts': ['WORKER_DATABASE_URL'],
        'reconciliation': ['WORKER_DATABASE_URL'],
    }.get(service, ['DATABASE_URL'])
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError('missing environment variables: ' + ', '.join(missing))
    if service in ('platform-api', 'tenant-api', 'media-api'):
        issuer = os.environ.get('OIDC_ISSUER', '')
        if 'localhost' in issuer or '127.0.0.1' in issuer:
            raise RuntimeError('OIDC_ISSUER must not be a local address when APP_ENV is stage or product')
        expected = 'platform-api' if service == 'platform-api' else 'tenant-api'
        if os.environ.get('OIDC_AUDIENCE') != expected:
            raise RuntimeError(f'OIDC_AUDIENCE must be {expected}')
    if service == 'tenant-api' and os.environ.get('OBJECT_SECURE', 'false').lower() not in ('1', 'true', 'yes'):
        raise RuntimeError('OBJECT_SECURE must be true when APP_ENV is stage or product')
