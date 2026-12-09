"""Media routes."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
import jwt
from fastapi import APIRouter, HTTPException
from backend.shared import db
from backend.shared.contracts.media_path import parse_path
from backend.shared.auth.oidc import verify_access_token
from backend.shared.auth import route_grant as routes

router = APIRouter()


@router.post('/internal/mediamtx/auth')
def media_auth(payload:dict):
    """MediaMTX HTTP auth callback: deny everything outside explicit path/action rules."""
    action,protocol=payload.get('action'),payload.get('protocol')
    try:
        tenant_id,_=parse_path(payload.get('path'))
    except (ValueError,TypeError):
        raise HTTPException(403,'Forbidden media path')
    if action=='publish' and protocol=='rtsp':
        if payload.get('user')!='publisher' and not str(payload.get('user','')).startswith('gw_'):
            raise HTTPException(401,'Invalid publisher')
        if not isinstance(payload.get('password'),str):raise HTTPException(401,'Invalid publisher')
        subject=None
    elif action=='read' and protocol in ('webrtc','rtsp'):
        token=payload.get('token') or payload.get('password')
        if isinstance(token,str) and token.startswith('Bearer '):token=token[7:]
        if not token:raise HTTPException(401,'Missing media token')
        try:
            hint=jwt.decode(token,options={'verify_signature':False})
            is_route=hint.get('iss')==routes.ISSUER
        except (jwt.PyJWTError,TypeError):
            is_route=False
        if is_route:
            # The unverified camera hint selects a scope, but routes.verify checks its
            # signature, issuer, audience, expiry, tenant and path before any DB access.
            claims=routes.verify(token,payload['path'],tenant_id,hint.get('camera_id'))
        else:
            claims=verify_access_token(token)
        subject=claims['sub']
    else:
        raise HTTPException(403,'Media action denied')
    with db.transaction(subject=subject,tenant_id=tenant_id) as conn:
        if subject:
            member=db.one(conn,'''SELECT role FROM tenant_memberships WHERE tenant_id=%s AND subject=%s''',
                          (tenant_id,subject))
            if not member or member['role'] not in (1,2,3):
                raise HTTPException(403,'No media permission')
        camera=db.one(conn,'SELECT id,site_id FROM cameras WHERE tenant_id=%s AND stream_path=%s AND deleted_at IS NULL',
                      (tenant_id,payload['path']))
        if not camera:raise HTTPException(403,'Unknown stream')
        if action=='read' and not db.one(conn,
           'SELECT tenant_can_access_site(%s,%s) AS allowed',
           (tenant_id,camera['site_id']))['allowed']:
            raise HTTPException(403,'No site media permission')
        if action=='read' and is_route and str(camera['id'])!=str(claims['camera_id']):
            raise HTTPException(403,'Route camera mismatch')
        if action=='read' and is_route:
            cutoff=db.one(conn,'SELECT revoked_at FROM route_cutoffs WHERE tenant_id=%s AND camera_id=%s',
                          (tenant_id,camera['id']))
            if cutoff and routes.token_revoked(claims,cutoff['revoked_at']):
                raise HTTPException(403,'Route token revoked')
        if action=='publish' and payload.get('user','').startswith('gw_'):
            if not db.one(conn,'''SELECT g.id FROM gateway_agents g JOIN cameras c
                ON c.tenant_id=g.tenant_id AND c.site_id=g.site_id
                WHERE g.tenant_id=%s AND g.id::text=%s AND c.id=%s AND g.enabled
                  AND g.secret_hash=%s''',
                (tenant_id,payload['user'][3:],camera['id'],sha256(payload['password'].encode()).digest())):
                raise HTTPException(401,'Invalid gateway publisher')
        elif action=='publish':
            credential=db.one(conn,'''SELECT secret_hash FROM publisher_credentials
                WHERE tenant_id=%s AND camera_id=%s AND enabled''',(tenant_id,camera['id']))
            if not credential or not hmac.compare_digest(
                    sha256(payload['password'].encode()).digest(),bytes(credential['secret_hash'])):
                raise HTTPException(401,'Invalid publisher')
    if action=='read':
        return {'expireAt':datetime.fromtimestamp(claims['exp'],timezone.utc).isoformat().replace('+00:00','Z')}
    return {'expireAt':(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat().replace('+00:00','Z')}

