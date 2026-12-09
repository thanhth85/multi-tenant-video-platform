"""Site gateway control protocol; scoped secret and no cross-site config."""
from hashlib import sha256
import hmac
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field
from backend.shared.contracts.base import InputModel
from datetime import datetime
from backend.shared import db
from backend.media.application.gateway_health import record as record_health

router=APIRouter()

class ChannelHealth(InputModel):
    camera_id: UUID
    state: str = Field(pattern='^(connected|disconnected|reconnecting|decoder_stalled)$')
    detail: str = Field(default='',max_length=300)

class GatewayHeartbeat(InputModel):
    channels: list[ChannelHealth] = Field(default_factory=list,max_length=1000)
    spool_bytes: int = Field(default=0,ge=0)
    applied_revision: int = Field(default=0,ge=0)

class GatewayEvent(InputModel):
    camera_id: UUID
    starts_at: datetime
    ends_at: datetime
    kind: str = Field(min_length=1,max_length=60)


def gateway_context(tenant_id:UUID,gateway_id:UUID,x_gateway_secret:str|None=Header(default=None)):
    if not x_gateway_secret:raise HTTPException(401,'Gateway credential required')
    with db.transaction(tenant_id=tenant_id) as conn:
        gateway=db.one(conn,'''SELECT site_id,secret_hash FROM gateway_agents
            WHERE tenant_id=%s AND id=%s AND enabled''',(tenant_id,gateway_id))
        if not gateway or not hmac.compare_digest(sha256(x_gateway_secret.encode()).digest(),bytes(gateway['secret_hash'])):
            raise HTTPException(401,'Invalid gateway credential')
        yield conn,gateway

@router.get('/internal/gateways/{tenant_id}/{gateway_id}/config')
def config(tenant_id:UUID,gateway_id:UUID,ctx=Depends(gateway_context)):
    conn,gateway=ctx
    rows=db.all_rows(conn,'''SELECT id,source_url,stream_path,target_fps,width,height,config_revision
        FROM cameras WHERE tenant_id=%s AND site_id=%s AND deleted_at IS NULL
        ORDER BY id LIMIT 1000''',(tenant_id,gateway['site_id']))
    return {'tenant_id':tenant_id,'site_id':gateway['site_id'],'cameras':rows}

@router.post('/internal/gateways/{tenant_id}/{gateway_id}/heartbeat')
def heartbeat(tenant_id:UUID,gateway_id:UUID,payload:GatewayHeartbeat,ctx=Depends(gateway_context)):
    conn,gateway=ctx
    conn.execute('''UPDATE gateway_agents SET last_seen=now(),status='online'
        WHERE tenant_id=%s AND id=%s''',(tenant_id,gateway_id))
    for channel in payload.channels:
        camera=db.one(conn,'''SELECT id FROM cameras WHERE tenant_id=%s AND site_id=%s
            AND id=%s AND deleted_at IS NULL''',(tenant_id,gateway['site_id'],channel.camera_id))
        if not camera:continue
        record_health(conn,tenant_id,channel.camera_id,channel.state,channel.detail)
    return {'accepted':True,'channels':len(payload.channels)}

@router.post('/internal/gateways/{tenant_id}/{gateway_id}/events',status_code=201)
def detection(tenant_id:UUID,gateway_id:UUID,payload:GatewayEvent,ctx=Depends(gateway_context)):
    conn,gateway=ctx
    if payload.starts_at.tzinfo is None or payload.ends_at.tzinfo is None or payload.ends_at<=payload.starts_at:
        raise HTTPException(400,'Invalid event window')
    if not db.one(conn,'''SELECT id FROM cameras WHERE tenant_id=%s AND site_id=%s AND id=%s
        AND deleted_at IS NULL''',(tenant_id,gateway['site_id'],payload.camera_id)):
        raise HTTPException(404,'Camera not assigned to gateway')
    return db.one(conn,'''INSERT INTO recording_events
        (tenant_id,camera_id,starts_at,ends_at,kind,created_by)
        VALUES(%s,%s,%s,%s,%s,%s) RETURNING id''',
        (tenant_id,payload.camera_id,payload.starts_at,payload.ends_at,
         payload.kind,f'gateway:{gateway_id}'))
