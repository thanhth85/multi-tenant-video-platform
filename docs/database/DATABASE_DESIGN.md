# Database design

The product uses two PostgreSQL 17.6 databases. Nothing joins them.

| Database | Process logins | What it owns |
| --- | --- | --- |
| CommonDB (`common`) | `platform_api` (function EXECUTE only), `common_dispatcher` | Plans, tenant and site identity, platform users and assignments, audit, operations, outbox, report rollups |
| TenantDB (`tenant`) | `tenant_api`, `media_runtime`, `tenant_worker` (BYPASSRLS), `tenant_provisioner` (function EXECUTE only) | Memberships, cameras, media metadata, usage, invoices, payments, route cutoffs, reconciliation findings |

`platform_api` cannot `SELECT` tenant tables. Reconciliation findings and payments stay in TenantDB, so the platform API does not read them.

## Provisioning and subscription changes

Creating a tenant or site writes CommonDB and an outbox row (`site.provision`, then `site.activate`). `common_outbox` POSTs the event to the private provisioner. `tenant_apply_provision` is idempotent on event id.

A subscription change uses `platform_set_subscription`. That function updates the CommonDB plan and enqueues `subscription.change`. The provisioner applies the plan on TenantDB only when `source_version` is newer. The dispatcher does not open TenantDB.

## Route cutoff, payments, reconciliation

* `route_cutoffs` stores `revoked_at` per camera. A route token is revoked when its `iat` is at or before that timestamp. `media_runtime` can read the row under RLS.
* `invoice_payments` records a ledger or external payment against a closed invoice. The idempotency key is unique per tenant.
* `reconciliation_findings` stores one row per tenant, kind, and UTC day. The worker compares usage-event sums with `usage_balances` and ready recording bytes.

SQL lives in `database/commondb/` and `database/tenantdb/`. Bootstrap is idempotent (`CREATE TABLE IF NOT EXISTS`, `CREATE OR REPLACE FUNCTION`). Role names are part of RLS (`current_user = 'media_runtime'`) and stay the same in every environment.
