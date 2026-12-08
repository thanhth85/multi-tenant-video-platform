"""Append-only tenant audit log; never include secrets or camera URL credentials."""
from psycopg.types.json import Jsonb

def record(ctx,action,target,detail=None):
    ctx.connection.execute('''INSERT INTO audit_events(tenant_id,actor,action,target,detail)
        VALUES(%s,%s,%s,%s,%s)''',
        (ctx.tenant_id,ctx.subject,action,str(target),Jsonb(detail or {})))
