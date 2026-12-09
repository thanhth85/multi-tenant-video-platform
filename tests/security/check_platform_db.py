"""Run inside platform-api; platform_api has functions, not direct camera grants."""
from pathlib import Path
import sys
from psycopg.errors import InsufficientPrivilege, UndefinedTable
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.common import db

manager='cccccccc-cccc-4ccc-8ccc-cccccccccccc'
operator='99999999-9999-4999-8999-999999999999'
with db.transaction(subject=manager) as conn:
    assert db.one(conn,'SELECT current_database() AS name')['name']=='common'
    assert db.one(conn,'SELECT platform_role() AS role')['role']==1
    assert {r['slug'] for r in db.all_rows(conn,'SELECT * FROM platform_tenant_stats()')}=={'demo-a','demo-b'}
with db.transaction(subject=operator) as conn:
    assert db.one(conn,'SELECT platform_role() AS role')['role']==2
    assert {r['slug'] for r in db.all_rows(conn,'SELECT * FROM platform_tenant_stats()')}=={'demo-a'}
with db.transaction(subject='eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee') as conn:
    assert db.one(conn,'SELECT platform_role() AS role')['role'] is None
for query in ('SELECT count(*) FROM cameras','SELECT count(*) FROM recordings'):
    try:
        with db.transaction(subject=manager) as conn: conn.execute(query)
    except (InsufficientPrivilege, UndefinedTable): pass
    else: raise AssertionError('Platform API read media table: '+query)
print('Platform Manager/Operator assignments and DB privilege isolation: PASS')
