"""Short-lived, path-scoped media grants; only issued after tenant authorization."""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
import jwt
from backend.common import settings

ISSUER='platform-route'
AUDIENCE='media-route'

def issue(tenant_id,camera_id,path,subject,seconds=180):
    if not settings.ROUTE_SIGNING_SECRET:raise HTTPException(503,'Route signing unavailable')
    now=datetime.now(timezone.utc)
    return jwt.encode({'iss':ISSUER,'aud':AUDIENCE,'sub':subject,'iat':now,
        'exp':now+timedelta(seconds=seconds),'tenant_id':str(tenant_id),
        'camera_id':str(camera_id),'path':path,'action':'read'},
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
