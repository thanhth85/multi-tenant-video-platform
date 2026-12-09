"""Run inside tenant-provisioner with the restricted private SQL login."""
from pathlib import Path
import sys
from psycopg.errors import InsufficientPrivilege
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.shared import db
with db.transaction() as conn:
    assert db.one(conn,'SELECT current_database() AS name')['name']=='tenant'
    assert db.one(conn,"SELECT has_function_privilege(current_user,'tenant_apply_provision(uuid,text,jsonb)','EXECUTE') AS allowed")['allowed']
    assert db.one(conn,"SELECT has_table_privilege(current_user,'cameras','SELECT') AS allowed")['allowed'] is False
    assert db.one(conn,"SELECT has_table_privilege(current_user,'tenant_memberships','INSERT') AS allowed")['allowed'] is False
print('Tenant projection consumer has execute-only function grant: PASS')
