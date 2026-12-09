"""Private metering callbacks, isolated from public tenant API."""
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException
from backend.shared import db
from backend.shared.config import settings
from backend.media.api.schemas.usage import UsageInput
from backend.shared.auth.secrets import secret_matches
router=APIRouter()

@router.post('/internal/usage',status_code=201)
def ingest(payload:UsageInput,x_meter_secret:str|None=Header(default=None)):
    if not secret_matches(settings.METER_WRITE_SECRET,x_meter_secret):
        raise HTTPException(401,'Unauthorized meter')
    at=payload.occurred_at
    if at.tzinfo is None or at>datetime.now(timezone.utc):
        raise HTTPException(400,'Event time must be UTC and not in the future')
    with db.transaction(tenant_id=payload.tenant_id) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(payload.tenant_id),))
        if not db.one(conn,'SELECT id FROM tenants WHERE id=%s',(payload.tenant_id,)):
            raise HTTPException(404,'Unknown tenant')
        previous=db.one(conn,'SELECT * FROM usage_events WHERE tenant_id=%s AND event_key=%s',
                        (payload.tenant_id,payload.event_key))
        if previous:
            same=(previous['camera_id']==payload.camera_id
                  and previous['occurred_at']==at and previous['hot_delta_bytes']==payload.hot_delta_bytes
                  and previous['archive_delta_bytes']==payload.archive_delta_bytes
                  and previous['egress_bytes']==payload.egress_bytes
                  and previous['policy_version']==payload.policy_version)
            if not same:raise HTTPException(409,'Idempotency key reused with different contents')
            return {'id':previous['id'],'duplicate':True}
        if payload.camera_id and not db.one(conn,'SELECT id FROM cameras WHERE id=%s AND tenant_id=%s',
                                            (payload.camera_id,payload.tenant_id)):
            raise HTTPException(404,'Camera not in tenant')
        if not db.one(conn,'''SELECT version FROM tenant_policies p WHERE p.tenant_id=%s
                    AND p.version=%s AND p.effective_at<=%s
                    AND NOT EXISTS (SELECT 1 FROM tenant_policies later
                      WHERE later.tenant_id=p.tenant_id AND later.version>p.version
                        AND later.effective_at<=%s)''',
                      (payload.tenant_id,payload.policy_version,at,at)):
            raise HTTPException(409,'Policy version not effective at event time')
        balance=db.one(conn,'SELECT * FROM usage_balances WHERE tenant_id=%s FOR UPDATE',
                       (payload.tenant_id,))
        if not balance:
            conn.execute('INSERT INTO usage_balances(tenant_id) VALUES(%s)',(payload.tenant_id,))
            balance=db.one(conn,'SELECT * FROM usage_balances WHERE tenant_id=%s FOR UPDATE',
                           (payload.tenant_id,))
        changed=payload.hot_delta_bytes or payload.archive_delta_bytes
        if changed and balance['last_storage_event_at'] and at<balance['last_storage_event_at']:
            raise HTTPException(409,'Storage events must be ingested in timestamp order')
        hot=balance['hot_bytes']+payload.hot_delta_bytes
        archive=balance['archive_bytes']+payload.archive_delta_bytes
        if hot<0 or archive<0:
            raise HTTPException(409,'Storage balance cannot be negative')
        conn.execute('''UPDATE usage_balances SET hot_bytes=%s,archive_bytes=%s,
            last_storage_event_at=CASE WHEN %s THEN %s ELSE last_storage_event_at END
            WHERE tenant_id=%s''',(hot,archive,bool(changed),at,payload.tenant_id))
        row=db.one(conn,'''INSERT INTO usage_events(tenant_id,event_key,camera_id,occurred_at,
            hot_delta_bytes,archive_delta_bytes,egress_bytes,policy_version)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
            (payload.tenant_id,payload.event_key,payload.camera_id,at,payload.hot_delta_bytes,
             payload.archive_delta_bytes,payload.egress_bytes,payload.policy_version))
        return {'id':row['id'],'duplicate':False}

