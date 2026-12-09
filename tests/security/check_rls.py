"""Run inside tenant-api with tenant_api credentials and the seeded demo sites."""
from pathlib import Path
import sys
from uuid import UUID
from psycopg.errors import InsufficientPrivilege, UndefinedTable, UndefinedFunction
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.common import db

a=UUID('11111111-1111-4111-8111-111111111111')
b=UUID('22222222-2222-4222-8222-222222222222')
alice='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
scoped='77777777-7777-4777-8777-777777777777'
viewer='eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee'
file_camera=UUID('10000000-0000-4000-8000-000000000001')
restricted=UUID('10000000-0000-4000-8000-000000000006')
with db.transaction(subject=alice,tenant_id=a) as conn:
    assert db.one(conn,'SELECT current_database() AS name')['name']=='tenant'
    assert db.one(conn,'SELECT count(*) AS n FROM cameras')['n']==6
    assert db.one(conn,'SELECT tenant_all_sites(%s) AS ok',(a,))['ok']
    assert db.one(conn,'SELECT count(*) AS n FROM cameras WHERE tenant_id=%s',(b,))['n']==0
with db.transaction(subject=scoped,tenant_id=a) as conn:
    assert db.one(conn,'SELECT count(*) AS n FROM cameras')['n']==1
    assert db.one(conn,'SELECT id FROM cameras WHERE id=%s',(file_camera,)) is None
    assert db.one(conn,'SELECT id FROM cameras WHERE id=%s',(restricted,)) is not None
    assert not db.one(conn,'SELECT tenant_all_sites(%s) AS ok',(a,))['ok']
with db.transaction(subject=viewer,tenant_id=a) as conn:
    assert db.one(conn,'SELECT count(*) AS n FROM cameras')['n']==5
    assert db.one(conn,'SELECT id FROM cameras WHERE id=%s',(restricted,)) is None
with db.transaction(subject='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',tenant_id=b) as conn:
    assert db.one(conn,'SELECT count(*) AS n FROM cameras WHERE tenant_id=%s',(a,))['n']==0
with db.transaction(tenant_id=a) as conn:
    assert db.one(conn,'SELECT count(*) AS n FROM cameras')['n']==0
    assert db.one(conn,'SELECT count(*) AS n FROM tenant_memberships')['n']==0
for query in ('SELECT count(*) FROM platform_users','SELECT * FROM platform_tenant_stats()'):
    try:
        with db.transaction(subject=alice,tenant_id=a) as conn: conn.execute(query)
    except (InsufficientPrivilege, UndefinedTable, UndefinedFunction): pass
    else: raise AssertionError('Tenant API accessed platform data: '+query)
print('Tenant and site RLS, context reset, separate DB privileges: PASS')
