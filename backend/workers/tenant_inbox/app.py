"""Private projection boundary. Bind only to the internal Compose network."""
from uuid import UUID
from decimal import Decimal
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import Field, model_validator
from backend.shared import db
from backend.shared.config import settings
from backend.shared.contracts.base import InputModel
from backend.shared.auth.secrets import secret_matches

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

class SubscriptionPayload(InputModel):
    tenant_id: UUID
    plan_code: str = Field(min_length=1, max_length=60)
    plan_version: int = Field(ge=1)
    source_version: int = Field(ge=1)
    camera_limit: int = Field(ge=1)
    max_retention_days: int = Field(ge=1)
    hot_included_tb: Decimal = Field(ge=0)
    monthly_usd: Decimal = Field(ge=0)

class AccountStatusPayload(InputModel):
    tenant_id: UUID
    manager_subject: str = Field(min_length=1, max_length=200)
    username: str | None = None
    email: str | None = None
    status: int


class ProvisionEvent(InputModel):
    event_id: UUID
    kind: str = Field(pattern=r'^(site\.(provision|activate)|subscription\.change|account\.status)$')
    payload: ProvisionPayload | SubscriptionPayload | AccountStatusPayload

    @model_validator(mode='after')
    def kind_matches_payload(self):
        if self.kind == 'subscription.change' and not isinstance(self.payload, SubscriptionPayload):
            raise ValueError('subscription.change requires a subscription payload')
        if self.kind == 'account.status' and not isinstance(self.payload, AccountStatusPayload):
            raise ValueError('account.status requires an account payload')
        if self.kind.startswith('site.') and not isinstance(self.payload, ProvisionPayload):
            raise ValueError('site events require a site payload')
        return self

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
