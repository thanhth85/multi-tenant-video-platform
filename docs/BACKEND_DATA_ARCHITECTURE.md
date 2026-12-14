# Backend and database ownership — v0.4

`backend/shared` contains transaction-scoped pools, JWT verification, role helpers, input/error contract, plans/domain and route signing. Each deployable entrypoint imports only its routers: `backend.platform.app`, `backend.tenant.app`, `backend.media.app`, and the private `backend.workers.tenant_inbox.app`. The worker `backend.workers.common_outbox` has **only CommonDB credentials**. Controller, recorder and operations use **only TenantDB worker credentials**.

| Runtime | DB role | Allowed capability |
| --- | --- | --- |
| Platform API | `platform_api` on CommonDB | EXECUTE audited Platform functions; no direct table or video access |
| Dispatcher | `common_dispatcher` on CommonDB | Lease/ack outbox, update operation/canonical status, update report rollup |
| Private provisioner | `tenant_provisioner` on TenantDB | EXECUTE `tenant_apply_provision` and `tenant_report_rollups`; no base table grants |
| Tenant API | `tenant_api` on TenantDB | Subject/tenant SET LOCAL and forced tenant/site RLS |
| Media API | `media_runtime` on TenantDB | Private authenticated media callbacks, still scoped to tenant context |
| Media controller/recorder/operations | `tenant_worker` on TenantDB | BYPASSRLS worker-only login; never attach to browser/API |

CommonDB tables: `plans`, `tenants`, `sites`, `platform_users`, `platform_tenant_assignments`, `platform_audit_events`, `platform_operations`, `platform_outbox`, `tenant_report_rollups`. TenantDB tables: immutable plan/tenant/site projections; `provision_inbox`; memberships/grants, cameras/health/events/credentials, gateways, placements, recording events/manifests, policies, usage events/balances, invoices, alerts and audit. There is no FK across DBs. Global IDs are UUID; platform and tenant role codes are separate SMALLINT domains. Account creation calls Keycloak from the API process and stores username, email and status in the owning database. Payment settlement and external analytics stay behind their own adapters, preserving these ownership boundaries.

`platform_create_tenant` and `platform_add_site_manager` write only CommonDB canonical rows plus an outbox event in one transaction. `tenant_apply_provision` stages the TenantDB projection, Manager and initial policy/balance under an event ID. A second event activates the site. The dispatcher marks canonical rows and operation active only after activation acknowledgement. Failed work retains attempt/error and retries. `tenant_context` requires an active local projection. The Platform function filters reports to assigned tenants using the transaction subject. Report rollups are stale-marked after 90 seconds. Polling every 30 seconds is only an integration baseline; replace with incremental counters and reconciliation for fleet scale.

The private HTTP secret protects the provisioner endpoint; its process has no published host port. In production use mTLS/workload identity and network policy, separate DB networks, rotated secret storage and migration tooling. Each process has a bounded psycopg pool (`DB_POOL_MAX`) on its single `DATABASE_URL`; Platform API cannot point its pool to TenantDB. Full cutover is described in [migration](MIGRATION_TWO_DATABASES.md).
