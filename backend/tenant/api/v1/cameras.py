"""Cameras routes."""
from uuid import UUID, uuid4
from hashlib import sha256
import secrets
from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg import IntegrityError
from backend.shared import db
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.tenant.domain.camera import validate_rtsp_url
from backend.tenant.api.v1.schemas.cameras import CameraInput, CameraPatch
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role
from backend.tenant.infrastructure.tenantdb.registry import get_plan, camera_json
from backend.tenant.infrastructure.tenantdb.health import STATE_SQL, tenant_summary

router = APIRouter()


@router.get('/api/v1/tenants/{tenant_id}/summary')
def summary(ctx:TenantContext=Depends(tenant_context)):
    conn = ctx.connection
    plan = get_plan(conn,ctx.tenant_id)
    used = db.one(conn,'SELECT tenant_camera_count(%s) AS count',(ctx.tenant_id,))['count']
    public_plan={key:plan[key] for key in ('code','version','camera_limit')}
    if ctx.role in ('manager','billing'):
        public_plan.update({key:plan[key] for key in ('max_retention_days','hot_included_tb','monthly_usd')})
    return {'tenant_id':ctx.tenant_id,'role':ctx.role,'plan':public_plan,'camera_count':used,
            'camera_remaining':plan['camera_limit']-used}

@router.get('/api/v1/tenants/{tenant_id}/health-summary')
def health_summary(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator','viewer')
    return tenant_summary(ctx.connection,ctx.tenant_id)

@router.get('/api/v1/tenants/{tenant_id}/subscription')
def subscription(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    return {'plan':get_plan(ctx.connection,ctx.tenant_id)}


@router.get('/api/v1/tenants/{tenant_id}/cameras')
def cameras(limit:int=100, offset:int=0, q:str='', site_id:UUID|None=None,
            status:str='', ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator','viewer')
    if not 1<=limit<=100 or offset<0 or len(q)>100 or status not in (
            '', 'connected', 'disconnected', 'reconnecting', 'decoder_stalled', 'unknown'):
        raise HTTPException(400,'Invalid pagination')
    where=f'''FROM cameras c LEFT JOIN camera_health h ON h.camera_id=c.id
        WHERE c.tenant_id=%s AND c.deleted_at IS NULL
          AND (%s='' OR c.name ILIKE ('%%'||%s||'%%'))
          AND (%s::uuid IS NULL OR c.site_id=%s::uuid)
          AND (%s='' OR {STATE_SQL}=%s)'''
    args=(ctx.tenant_id,q,q,site_id,site_id,status,status)
    total=db.one(ctx.connection,'SELECT count(c.id) AS count '+where,args)['count']
    rows = db.all_rows(ctx.connection,f'''SELECT c.*, {STATE_SQL} AS health_status
        {where} ORDER BY c.created_at,c.id LIMIT %s OFFSET %s''',(*args,limit,offset))
    return {'total':total,'cameras':[camera_json(row) for row in rows]}

@router.get('/api/v1/tenants/{tenant_id}/cameras/{camera_id}/events')
def camera_events(camera_id:UUID,limit:int=100,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator','viewer')
    if not 1<=limit<=100:raise HTTPException(400,'Invalid limit')
    if not db.one(ctx.connection,'''SELECT id FROM cameras WHERE tenant_id=%s AND id=%s''',
                  (ctx.tenant_id,camera_id)):
        raise HTTPException(404,'Camera not found')
    return {'events':db.all_rows(ctx.connection,'''SELECT id,status,detail,occurred_at FROM camera_events
        WHERE tenant_id=%s AND camera_id=%s ORDER BY id DESC LIMIT %s''',
        (ctx.tenant_id,camera_id,limit))}



@router.post('/api/v1/tenants/{tenant_id}/cameras',status_code=201)
def add_camera(payload:CameraInput,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator')
    if not payload.name.strip():
        raise HTTPException(400,'Camera name is required')
    try:
        source_url = validate_rtsp_url(payload.source_url)
    except ValueError as exc:
        raise HTTPException(400,'Invalid RTSP URL') from exc
    conn=ctx.connection
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(ctx.tenant_id),))
    plan=get_plan(conn,ctx.tenant_id)
    count=db.one(conn,'SELECT tenant_camera_count(%s) AS count',(ctx.tenant_id,))['count']
    if count>=plan['camera_limit']:
        raise HTTPException(409,'Camera quota reached')
    if not db.one(conn,'SELECT id FROM sites WHERE tenant_id=%s AND id=%s',
                                      (ctx.tenant_id,payload.site_id)):
        raise HTTPException(404,'Site not found')
    camera_id=uuid4()
    path=f't/{ctx.tenant_id}/{camera_id}'
    try:
        with conn.transaction():
            conn.execute('''INSERT INTO cameras(id,tenant_id,name,source_url,stream_path,site_id,target_fps,width,height)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)''',(camera_id,ctx.tenant_id,payload.name.strip(),
                source_url,path,payload.site_id,payload.target_fps,payload.width,payload.height))
    except IntegrityError as exc:
        raise HTTPException(409,'Camera already registered or invalid') from exc
    record(ctx,'camera.create',camera_id,{'site_id':str(payload.site_id) if payload.site_id else None})
    return {'id':camera_id,'stream_path':path,'status':'registered',
            'note':'Provision a site publisher for this path; registration alone does not start ingest.'}



@router.put('/api/v1/tenants/{tenant_id}/cameras/{camera_id}')
def edit_camera(camera_id:UUID,payload:CameraPatch,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','operator')
    existing=db.one(ctx.connection,'SELECT * FROM cameras WHERE tenant_id=%s AND id=%s AND deleted_at IS NULL',
                    (ctx.tenant_id,camera_id))
    if not existing:raise HTTPException(404,'Camera not found')
    changes=payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(400,'Supply at least one non-null camera field')
    values={key:changes.get(key,existing[key]) for key in ('name','source_url','site_id','target_fps','width','height')}
    values['name']=values['name'].strip()
    if not values['name']:raise HTTPException(400,'Camera name is required')
    try:values['source_url']=validate_rtsp_url(values['source_url'])
    except ValueError as exc:raise HTTPException(400,'Invalid RTSP URL') from exc
    if not values['site_id']:
        raise HTTPException(422,'Camera must belong to an assigned site')
    if not db.one(ctx.connection,'SELECT id FROM sites WHERE tenant_id=%s AND id=%s',
                                        (ctx.tenant_id,values['site_id'])):
        raise HTTPException(404,'Site not found')
    try:
        with ctx.connection.transaction():
            row=db.one(ctx.connection,'''UPDATE cameras SET name=%s,source_url=%s,site_id=%s,target_fps=%s,width=%s,height=%s,
                config_revision=config_revision+1
                WHERE tenant_id=%s AND id=%s AND deleted_at IS NULL RETURNING id,stream_path''',
                (*values.values(),ctx.tenant_id,camera_id))
    except IntegrityError as exc:raise HTTPException(409,'Camera source already registered') from exc
    if not row:raise HTTPException(404,'Camera not found')
    ctx.connection.execute('''INSERT INTO camera_events(tenant_id,camera_id,status,detail)
        VALUES(%s,%s,%s,%s)''',(ctx.tenant_id,camera_id,'configuration_changed','Metadata updated'))
    record(ctx,'camera.update',camera_id,{'fields':list(changes)})
    return {'updated':True,'stream_path':row['stream_path'],
            'note':'Site agent must apply the new source/FPS configuration.'}



@router.delete('/api/v1/tenants/{tenant_id}/cameras/{camera_id}')
def remove_camera(camera_id:UUID,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager')
    row=db.one(ctx.connection,'''UPDATE cameras SET deleted_at=now() WHERE tenant_id=%s AND id=%s
        AND deleted_at IS NULL RETURNING id''',(ctx.tenant_id,camera_id))
    if not row:raise HTTPException(404,'Camera not found')
    ctx.connection.execute('''INSERT INTO camera_events(tenant_id,camera_id,status,detail)
        VALUES(%s,%s,%s,%s)''',(ctx.tenant_id,camera_id,'deleted','Media access revoked; site publisher must stop'))
    record(ctx,'camera.delete',camera_id)
    return {'deleted':True}


@router.post('/api/v1/tenants/{tenant_id}/cameras/{camera_id}/publisher-credential')
def issue_publisher_credential(camera_id:UUID,response:Response,
                               ctx:TenantContext=Depends(tenant_context)):
    """Issue or rotate one camera's RTSP ingest secret; return it once."""
    require_role(ctx,'manager')
    camera=db.one(ctx.connection,'''SELECT stream_path FROM cameras
        WHERE tenant_id=%s AND id=%s AND deleted_at IS NULL''',(ctx.tenant_id,camera_id))
    if not camera:raise HTTPException(404,'Camera not found')
    secret=secrets.token_urlsafe(32)
    ctx.connection.execute('''INSERT INTO publisher_credentials(camera_id,tenant_id,secret_hash)
        VALUES(%s,%s,%s) ON CONFLICT (camera_id) DO UPDATE
        SET secret_hash=EXCLUDED.secret_hash,enabled=true,created_at=now()''',
        (camera_id,ctx.tenant_id,sha256(secret.encode()).digest()))
    record(ctx,'publisher.rotate',camera_id)
    response.headers['Cache-Control']='no-store'
    return {'username':'publisher','password':secret,'stream_path':camera['stream_path'],
            'note':'Copy once to the site publisher; rotating does not stop an existing RTSP session.'}

