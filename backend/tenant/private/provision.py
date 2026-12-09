"""Private projection boundary. Bind only to the internal Compose network."""
from uuid import UUID
from decimal import Decimal
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import Field
from backend.common import db, settings
from backend.common.contract import InputModel
from backend.common.security import secret_matches

class ProvisionPayload(InputModel):
    tenant_id: UUID
    slug: str = Field(pattern=r'^[a-z0-9][a-z0-9-]{2,62}$')
    plan_code: str = Field(min_length=1, max_length=60)
    plan_version: int = Field(ge=1)
    site_id: UUID
    site_name: str = Field(min_length=1, max_length=100)
    manager_subject: str = Field(min_length=1, max_length=200)
    source_version: int = Field(ge=1)
    camera_limit: int = Field(ge=1)
    max_retention_days: int = Field(ge=1)
    hot_included_tb: Decimal = Field(ge=0)
    monthly_usd: Decimal = Field(ge=0)

class ProvisionEvent(InputModel):
    event_id: UUID
    kind: str = Field(pattern=r'^site\.(provision|activate)$')
    payload: ProvisionPayload

app = FastAPI(title='Tenant private provisioner', docs_url=None, redoc_url=None,
              openapi_url=None)

def authorize(x_provision_secret: str | None = Header(default=None)):
    if not secret_matches(settings.PROVISION_SECRET, x_provision_secret):
        raise HTTPException(401, 'Unauthorized')

@app.post('/internal/provision')
def provision(event: ProvisionEvent, _auth=Depends(authorize)):
    with db.transaction() as conn:
        row = db.one(conn, 'SELECT tenant_apply_provision(%s,%s,%s::jsonb) AS applied',
                     (event.event_id, event.kind, event.payload.model_dump_json()))
    return {'applied': row['applied']}

@app.get('/internal/report-rollups')
def rollups(_auth=Depends(authorize)):
    with db.transaction() as conn:
        return {'rows': db.all_rows(conn, 'SELECT * FROM tenant_report_rollups()')}

@app.get('/healthz')
def health():
    return {'status': 'ok'}
