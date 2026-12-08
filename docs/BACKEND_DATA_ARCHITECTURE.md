# Backend / data boundaries — v0.3

The repository has three FastAPI entrypoints in one backend package: **platform_main**, **tenant_main** and private **media_main**. app_factory installs shared request IDs, Prometheus instrumentation and HTTP/validation error handlers; contract.InputModel rejects unknown input fields. An entrypoint registers only its own routers. See the [README API/table map](../README.md#public-and-private-api-map) for the exact public and internal paths.

| Entry point | PostgreSQL login | Allowed business tables / functions |
| --- | --- | --- |
| Platform API | platform_api | No direct tenant/media table SELECT; gated platform_role, tenant stats, operator/assignment/provisioning SECURITY DEFINER functions |
| Tenant API | tenant_api | Forced tenant/site RLS on memberships/grants, cameras/sites, health/events, recordings, policy, ledger and invoices |
| Media API | media_runtime | Private callback reads/writes for publisher/gateway/health/meter; tenant context remains mandatory; no public host port |
| Controller/recorder/operations | platform_worker | Worker-only SELECT/INSERT/UPDATE to fleet tables; BYPASSRLS requires separate network and secret isolation |

One PostgreSQL database is intentional: creating a tenant, its first site, its first Tenant Manager, site grant and initial policy is one transaction. The Platform Operator who created it is assigned that tenant in the same transaction. Platform Manager can grant/revoke other Operator assignments. Site provisioning for an existing tenant checks that the Platform Operator was already assigned. No Platform role implies tenant media permission. At the current code stage there is one authoritative membership role per tenant and any number of site grants. Codes: Platform 1 Manager, 2 Operator; Tenant 1 Manager, 2 Operator, 3 Viewer, 4 Billing.

The Tenant API authenticates JWT issuer/signature/audience/expiry, then reads the subject's tenant membership. db.transaction sets app.subject/app.tenant_id using SET LOCAL. A separate DB function tests site grants for the requested camera or its recording/event/route. Platform stats filter assignment **within the audited SQL function**, not in React. Tenant Manager may delegate only existing site grants to Operator/Viewer/Billing; it may not appoint a Manager or delegate sites it does not own. The RLS policy also prevents direct member updates outside that Manager's grant set. A Manager/ Billing user needs all site grants for tenant-wide invoice and policy operations. Media read auth rechecks site access after token signature verification, so a stale short-lived route alone does not authorize a camera.

PostgreSQL functions using SECURITY DEFINER are owned by the bootstrap owner, revoke PUBLIC execution and set a controlled search_path. Platform API does not receive base-table grants; the legacy platform_runtime role is made NOLOGIN and its grants revoked when upgrading a development database. The current PostgreSQL text-role conversion and legacy-role removal have only been **parsed**, not executed against a retained volume here. Back up, rehearse on a copy and verify the least-privilege table grants before migration.

## Database relations

| Area | Tables / primary edges | Rule |
| --- | --- | --- |
| Platform identity | platform_users → platform_tenant_assignments → tenants; platform_audit_events | Manager all tenants, Operator assigned tenants; report scans only allowed rows |
| Tenant users | tenants → tenant_memberships → tenant_site_grants → sites | Scoped site grant cannot be widened by a Tenant Manager |
| Media ingress | sites → gateway_agents; cameras → publisher_credentials, camera_health, camera_events | Camera needs site_id; credentials hash only; gateway can pull its assigned site |
| Media placement | media_nodes → camera_assignments → cameras | Route requires live lease; multi-origin epoch fencing pending |
| Recording | cameras → recording_events, recordings; recordings → object key in MinIO | Site RLS, SHA-256, retention and legal hold; byte-range playback API |
| Usage/billing | plans → tenants → tenant_policies → usage_events/usage_balances → invoices | Billing sees assigned-camera events; invoice needs all-site scope; late-event watermark pending |
| Alerts/audit | alerts, audit_events | Camera alerts site-scoped; tenant audit endpoint currently returns own actor events |

Named write/read/ledger pools in db.py use environment DSNs; Compose uses the same primary per API login, not a replica or multi-database transaction. Budget pool capacity per replica against PostgreSQL max connections; platform_tenant_stats currently aggregates source health synchronously and needs per-tenant/site rollups and query limits before 100k–500k cameras. Redis only rate-limits route issuance; PostgreSQL is authoritative for entitlement and site access. Gateway keeps source credentials in a site-local file, and production needs secret management, TLS/mTLS and immutable audit export.

The UI and API can assign **existing OIDC subjects**; neither provisions a new Keycloak human identity. A central billing invoice cannot safely be shown to a region-only Billing member. This reference returns 403 until that identity has every site grant; a future regional invoice requires site-attributed line items and a contractual billing rule. The private media role is reachable only on the Compose network, but production needs network policy and workload identity before exposing this design to untrusted networks.
