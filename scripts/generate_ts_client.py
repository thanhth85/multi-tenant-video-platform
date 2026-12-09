"""Generate typed fetch wrappers from the exported OpenAPI documents."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.shared.contracts.responses import ALIASES, BINARY

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend' / 'src' / 'generated'
SPEC = ROOT / 'contracts' / 'openapi'


def ts_type(schema):
    if not schema:
        raise ValueError('empty schema')
    if '$ref' in schema:
        return schema['$ref'].rsplit('/', 1)[-1]
    if 'anyOf' in schema:
        options = schema['anyOf']
        nullable = any(item.get('type') == 'null' for item in options)
        parts = []
        for item in options:
            if item.get('type') == 'null':
                continue
            parts.append(ts_type(item))
        rendered = ' | '.join(dict.fromkeys(parts)) or 'null'
        if nullable and 'null' not in rendered.split(' | '):
            rendered = f'{rendered} | null'
        return rendered
    kind = schema.get('type')
    if kind == 'array':
        return f'{ts_type(schema.get("items") or {"type": "string"})}[]'
    if kind == 'object':
        properties = schema.get('properties') or {}
        if not properties and schema.get('additionalProperties'):
            extra = schema['additionalProperties']
            if extra is True:
                extra = {'type': 'string'}
            return f'Record<string, {ts_type(extra)}>'
        raise ValueError(f'inline object is not a named schema: {schema}')
    mapped = {'string': 'string', 'integer': 'number', 'number': 'number', 'boolean': 'boolean'}
    if kind not in mapped:
        raise ValueError(f'unsupported schema type {kind}')
    return mapped[kind]


def interfaces(spec):
    blocks = []
    for name, schema in sorted((spec.get('components') or {}).get('schemas', {}).items()):
        if schema.get('type') != 'object':
            continue
        required = set(schema.get('required') or [])
        fields = []
        for prop, child in schema.get('properties', {}).items():
            optional = '' if prop in required else '?'
            fields.append(f'  {prop}{optional}: {ts_type(child)};')
        body = '\n'.join(fields)
        blocks.append(f'export interface {name} {{\n{body}\n}}')
    return '\n\n'.join(blocks)


def function_name(method, path):
    alias = ALIASES.get((method, path))
    if alias:
        return alias
    parts = [part for part in path.split('/') if part and part not in ('api', 'v1') and not part.startswith('{')]
    return method.lower() + ''.join(part.replace('-', ' ').title().replace(' ', '') for part in parts)


def param_name(raw):
    head, *rest = raw.split('_')
    return head + ''.join(part.title() for part in rest)


def success_ref(operation):
    responses = operation.get('responses') or {}
    for code in ('200', '201', '202', '204'):
        content = ((responses.get(code) or {}).get('content') or {}).get('application/json')
        if content and content.get('schema'):
            return ts_type(content['schema'])
    raise ValueError('operation has no JSON success schema')


def body_type(operation):
    content = ((operation.get('requestBody') or {}).get('content') or {}).get('application/json') or {}
    schema = content.get('schema')
    return ts_type(schema) if schema else None


def emit(spec, area):
    functions = []
    for path, methods in sorted(spec['paths'].items()):
        if not path.startswith('/api/v1/'):
            continue
        platform = path.startswith('/api/v1/platform/')
        if area == 'platform' and not platform:
            continue
        if area == 'tenant' and platform:
            continue
        for method, operation in sorted(methods.items()):
            if method.upper() not in ('GET', 'POST', 'PUT', 'DELETE', 'PATCH'):
                continue
            verb = method.upper()
            if (verb, path) in BINARY:
                args = [param_name(part[1:-1]) + ': string' for part in re.findall(r'\{[^}]+\}', path)]
                rendered = path
                for part in re.findall(r'\{[^}]+\}', path):
                    rendered = rendered.replace(part, '${encodeURIComponent(' + param_name(part[1:-1]) + ')}')
                functions.append(
                    f'export function {function_name(verb, path)}({", ".join(args)}): string {{\n'
                    f'  return `{rendered}`;\n}}')
                continue
            result = success_ref(operation)
            params = [param_name(part[1:-1]) + ': string' for part in re.findall(r'\{[^}]+\}', path)]
            payload = body_type(operation)
            signature = ['token: string', *params]
            if payload:
                signature.append(f'body: {payload}')
            signature.append('query?: Query')
            rendered = path
            for part in re.findall(r'\{[^}]+\}', path):
                rendered = rendered.replace(part, '${encodeURIComponent(' + param_name(part[1:-1]) + ')}')
            call = (f'request<{result}>("{area}", withQuery(`{rendered}`, query), token'
                    + (f', "{verb}", body' if payload or verb != 'GET' else '') + ')')
            if not payload and verb != 'GET':
                call = f'request<{result}>("{area}", withQuery(`{rendered}`, query), token, "{verb}")'
            functions.append(
                f'export function {function_name(verb, path)}({", ".join(signature)}): Promise<{result}> {{\n'
                f'  return {call};\n}}')
    header = '''import { request } from '../shared/api/client';

type Query = Record<string, string | number | boolean | null | undefined>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

'''
    return header + interfaces(spec) + '\n\n' + '\n\n'.join(functions) + '\n'


def main():
    platform = json.loads((SPEC / 'platform.v1.json').read_text(encoding='utf-8'))
    tenant = json.loads((SPEC / 'tenant.v1.json').read_text(encoding='utf-8'))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'platform-client.ts').write_text(emit(platform, 'platform'), encoding='utf-8')
    (OUT / 'tenant-client.ts').write_text(emit(tenant, 'tenant'), encoding='utf-8')
    print(f'wrote {OUT}/platform-client.ts and tenant-client.ts')


if __name__ == '__main__':
    main()
