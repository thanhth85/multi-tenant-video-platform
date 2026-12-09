"""Write public OpenAPI documents. Does not change response serialization."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.platform.app import app as platform_app
from backend.shared.contracts.responses import BINARY, CATALOG
from backend.tenant.app import app as tenant_app

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'contracts' / 'openapi'


def rewrite_refs(node):
    if isinstance(node, dict):
        ref = node.get('$ref')
        if isinstance(ref, str) and '/$defs/' in ref:
            node['$ref'] = '#/components/schemas/' + ref.rsplit('/', 1)[-1]
        for value in node.values():
            rewrite_refs(value)
    elif isinstance(node, list):
        for item in node:
            rewrite_refs(item)


def statuses_for(app):
    found = {}
    for route in app.routes:
        methods = getattr(route, 'methods', None)
        path = getattr(route, 'path', None)
        if not methods or not path or not path.startswith('/api/'):
            continue
        for method in methods - {'HEAD', 'OPTIONS'}:
            found[(method, path)] = str(route.status_code or 200)
    return found


def install_schemas(spec, statuses):
    components = spec.setdefault('components', {}).setdefault('schemas', {})
    for key, model in CATALOG.items():
        method, path = key
        operation = (spec.get('paths') or {}).get(path, {}).get(method.lower())
        if operation is None:
            continue
        schema = model.model_json_schema(ref_template='#/components/schemas/{model}')
        nested = schema.pop('$defs', {})
        rewrite_refs(schema)
        for name, child in nested.items():
            rewrite_refs(child)
            components[name] = child
        components[model.__name__] = schema
        status = statuses.get(key, '200')
        slot = operation.setdefault('responses', {}).setdefault(status, {'description': 'Success'})
        slot['description'] = 'Success'
        slot.setdefault('content', {}).setdefault('application/json', {})['schema'] = {
            '$ref': f'#/components/schemas/{model.__name__}'}
    return spec


def attach(app):
    spec = app.openapi()
    found = statuses_for(app)
    return install_schemas(spec, found), set(found)


def public_document(spec):
    spec['paths'] = {path: item for path, item in spec['paths'].items() if path.startswith('/api/')}
    return spec


def main():
    platform, platform_seen = attach(platform_app)
    tenant, tenant_seen = attach(tenant_app)
    expected = set(CATALOG) | BINARY
    missing = expected - platform_seen - tenant_seen
    if missing:
        raise SystemExit('catalog paths not mounted: ' + ', '.join(f'{m} {p}' for m, p in sorted(missing)))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'platform.v1.json').write_text(json.dumps(public_document(platform), indent=2) + '\n', encoding='utf-8')
    (OUT / 'tenant.v1.json').write_text(json.dumps(public_document(tenant), indent=2) + '\n', encoding='utf-8')
    print(f'wrote {OUT}/platform.v1.json and tenant.v1.json')


if __name__ == '__main__':
    main()
