# Backend structure

Public HTTP routes are `/api/v1/...`. Private callbacks stay under `/internal/...`.

| Package | May import | Database |
| --- | --- | --- |
| `backend/shared` | nothing else in `backend` | the process DSN |
| `backend/platform` | `shared` | CommonDB |
| `backend/tenant` | `shared` | TenantDB |
| `backend/media` | `shared`, `tenant.domain` | TenantDB |
| `backend/workers/common_outbox`, `report_projection` | `shared` | CommonDB only |
| `backend/workers/tenant_inbox`, `quota_alerts`, `reconciliation` | `shared`, `tenant` | TenantDB only |

Entrypoints:

* `backend.platform.app:app` — platform API
* `backend.tenant.app:app` — tenant API
* `backend.media.app:app` — media callbacks
* `python -m backend.workers.common_outbox` — outbox delivery, including `subscription.change`
* `python -m backend.workers.report_projection` — rollup poll
* `python -m backend.workers.tenant_inbox.app` — private provisioner
* `python -m backend.workers.quota_alerts` — quota alerts (metrics on 9104)
* `python -m backend.workers.reconciliation` — ledger drift (metrics on 9105)

`operations/worker.py` remains a compatibility import of the quota worker.

## Features that cross the process boundary

* **Subscriptions.** `PUT /api/v1/platform/tenants/{id}/subscription` calls `platform_set_subscription` and returns 202. TenantDB changes only when the provisioner applies `subscription.change`.
* **Accounts.** `POST /api/v1/platform/accounts` and `POST /api/v1/platform/tenants/provision` are platform-manager only. They create the Keycloak user with `OIDC_ADMIN_*` and store username, email and status. The password is returned once and is not written to either database.
* **Payments.** `POST /api/v1/tenants/{id}/invoices/{month}/payments` writes `invoice_payments` in the tenant transaction.
* **Route revocation.** `POST /api/v1/tenants/{id}/cameras/{camera_id}/route/revoke` upserts `route_cutoffs`. Media auth reads that row for route tokens.
* **Reconciliation.** The worker writes findings. `GET /api/v1/tenants/{id}/reconciliation` is the full-site manager view. The platform API does not serve them.

## OpenAPI clients

`scripts/export_openapi.py` writes `contracts/openapi/platform.v1.json` and `tenant.v1.json`. Response schemas are attached to the document only; handlers still return their existing JSON. `scripts/generate_ts_client.py` writes `frontend/src/generated/platform-client.ts` and `tenant-client.ts`.

Stage and product call `settings.validate(service)` during startup. Development and QA keep local defaults so the offline tests can import the apps.
