"""Camera-scoped progress reports for demo publishers or provisioned publishers."""
from hashlib import sha256
from uuid import UUID
import hmac

from fastapi import APIRouter, Header, HTTPException
from pydantic import Field
from backend.shared.contracts.base import InputModel

from backend.shared import db
from backend.media.application.gateway_health import record as record_health

router = APIRouter()


class PublisherHealth(InputModel):
    state: str = Field(pattern='^(connected|disconnected|reconnecting|decoder_stalled)$')
    detail: str = Field(default='', max_length=300)


@router.post('/internal/publishers/{tenant_id}/{camera_id}/heartbeat')
def heartbeat(tenant_id: UUID, camera_id: UUID, payload: PublisherHealth,
              x_publisher_secret: str | None = Header(default=None)):
    if not x_publisher_secret:
        raise HTTPException(401, 'Publisher credential required')
    with db.transaction(tenant_id=tenant_id) as conn:
        row = db.one(conn, '''SELECT p.secret_hash FROM publisher_credentials p
            JOIN cameras c ON c.id=p.camera_id AND c.tenant_id=p.tenant_id
            WHERE p.tenant_id=%s AND p.camera_id=%s AND p.enabled AND c.deleted_at IS NULL''',
            (tenant_id, camera_id))
        if not row or not hmac.compare_digest(bytes(row['secret_hash']),
                                              sha256(x_publisher_secret.encode()).digest()):
            raise HTTPException(401, 'Invalid publisher credential')
        record_health(conn, tenant_id, camera_id, payload.state, payload.detail)
    return {'accepted': True}
