"""Short-lived, path-scoped media grants; only issued after tenant authorization."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import HTTPException
import jwt
from backend.shared.config import settings

ISSUER='platform-route'
AUDIENCE='media-route'

def issue(tenant_id,camera_id,path,subject,seconds=180):
    if not settings.ROUTE_SIGNING_SECRET:raise HTTPException(503,'Route signing unavailable')
    now=datetime.now(timezone.utc)
    return jwt.encode({'iss':ISSUER,'aud':AUDIENCE,'sub':subject,'iat':now,
        'exp':now+timedelta(seconds=seconds),'tenant_id':str(tenant_id),
        'camera_id':str(camera_id),'path':path,'action':'read','jti':uuid4().hex},
        settings.ROUTE_SIGNING_SECRET,algorithm='HS256')

def verify(token,path,tenant_id,camera_id):
    if not settings.ROUTE_SIGNING_SECRET:raise HTTPException(401,'Route token unavailable')
    try:
        claims=jwt.decode(token,settings.ROUTE_SIGNING_SECRET,algorithms=['HS256'],
            issuer=ISSUER,audience=AUDIENCE,
            options={'require':['exp','iat','iss','sub','aud','path','tenant_id','camera_id']})
    except jwt.PyJWTError as exc:raise HTTPException(401,'Invalid route token') from exc
    if (claims['path']!=path or claims['tenant_id']!=str(tenant_id)
            or claims['camera_id']!=str(camera_id) or claims.get('action')!='read'):
        raise HTTPException(403,'Route scope mismatch')
    return claims


def token_revoked(claims, revoked_at):
    """True when the grant was issued at or before the camera cutoff."""
    if revoked_at is None:
        return False
    issued = datetime.fromtimestamp(claims['iat'], timezone.utc)
    if revoked_at.tzinfo is None:
        revoked_at = revoked_at.replace(tzinfo=timezone.utc)
    return issued <= revoked_at
