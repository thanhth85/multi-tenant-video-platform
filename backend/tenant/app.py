"""Tenant API. Private media callbacks are a different process."""
from backend.shared.http.app_factory import create_app
from backend.tenant.api.v1 import (
    alerts, audit, cameras, invoices, live_routes, members, playback, policy,
    reconciliation, session, sites, usage,
)

app = create_app('tenant-api', (
    session.router, cameras.router, policy.router, usage.router, sites.router,
    live_routes.router, playback.router, alerts.router, invoices.router,
    audit.router, members.router, reconciliation.router,
))
