"""Keep process and database ownership visible in imports."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'backend'

def module_of(path):
    parts = list(path.relative_to(ROOT).with_suffix('').parts)
    if parts[-1] == '__init__':
        parts = parts[:-1]
    return 'backend.' + '.'.join(parts)

def imported(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append(node.module)
    return found

def owner(module):
    parts = module.split('.')
    if parts[1] == 'workers':
        return 'workers.' + parts[2] if len(parts) > 2 else 'workers'
    return parts[1]

def allowed(module, target):
    src = owner(module)
    dst = owner(target)
    if src == 'shared':
        return dst == 'shared'
    if src == 'platform':
        return dst in ('platform', 'shared')
    if src == 'tenant':
        return dst in ('tenant', 'shared')
    if src == 'media':
        return dst in ('media', 'shared') or target.startswith('backend.tenant.domain')
    if src in ('workers.common_outbox', 'workers.report_projection'):
        return dst in ('shared', src)
    if src == 'workers':
        return dst == 'shared' or dst.startswith('workers.')
    if src.startswith('workers.'):
        return dst in ('shared', 'tenant', src)
    return False

violations = []
for path in ROOT.rglob('*.py'):
    module = module_of(path)
    for target in imported(path):
        if target.startswith('backend.') and not allowed(module, target):
            violations.append(f'{module} imports {target}')
if violations:
    raise SystemExit('\n'.join(violations))
print('Import boundaries: PASS')
