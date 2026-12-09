"""Tenant API and separately authenticated private media callbacks."""
from backend.common.app_factory import create_app
from backend.tenant.api import (auth, cameras, policies, usage, sites, routing, recordings,
                         alerts, billing, audit, tenants)

app = create_app('tenant', (auth.router, cameras.router, policies.router,
    usage.router, sites.router, routing.router, recordings.router, alerts.router,
    billing.router, audit.router, tenants.router))
