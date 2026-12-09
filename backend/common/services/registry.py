from fastapi import HTTPException
from backend.common import db


def get_plan(conn, tenant_id):
    plan = db.one(conn, '''SELECT p.* FROM tenants t JOIN plans p
        ON (t.plan_code,t.plan_version)=(p.code,p.version) WHERE t.id=%s''', (tenant_id,))
    if not plan:
        raise HTTPException(404, 'Tenant not found')
    return plan



def camera_json(row):
    return {'id':row['id'], 'name':row['name'], 'stream_path':row['stream_path'],
            'target_fps':row['target_fps'], 'width':row['width'], 'height':row['height'],
            'site_id':row.get('site_id'), 'config_revision':row.get('config_revision',1),
            'has_source':bool(row['source_url']),
            'status':row.get('health_status','unknown')}

