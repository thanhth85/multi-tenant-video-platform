# Multi-Tenant Video Surveillance Platform — v0.4

Personal B2B multi-tenant video surveillance platform (FastAPI, PostgreSQL, React).

A single-host **development and integration reference**. Platform Console and Tenant Console are separate React builds and FastAPI processes. CommonDB owns Platform identities/assignments and canonical tenant/site metadata; TenantDB owns tenant access, cameras, media metadata, policy, usage, recordings and invoices. MediaMTX/FFmpeg carry video outside Python. This is not a measured 100-tenant / 100,000–500,000-camera deployment. See [REPORT.md](REPORT.md) for evidence and limits. Design notes: [database ERD and physical schema](docs/database/DATABASE_DESIGN.md), [backend](docs/backend/BACKEND_STRUCTURE.md), [frontend](docs/frontend/FRONTEND_STRUCTURE.md), [environments](docs/deploy/ENVIRONMENTS_AND_DOCKER.md).

## Documents

| Group | File | Description |
| --- | --- | --- |
| Requirements | [docs/requirements/REQUIREMENTS.md](docs/requirements/REQUIREMENTS.md) | Requirements for the running platform: actors, account rules, and what is out of scope. |
| Analysis | [docs/analysis/ANALYSIS.md](docs/analysis/ANALYSIS.md) | Analysis of login, account status, console URLs, site access, and notice colors. |
| Solution architecture | [docs/architecture/SOLUTION-ARCHITECTURE.md](docs/architecture/SOLUTION-ARCHITECTURE.md) | Solution architecture: two consoles, two databases, outbox provisioning, and passwords kept in Keycloak. |
| System architecture | [docs/architecture/SYSTEM-ARCHITECTURE.md](docs/architecture/SYSTEM-ARCHITECTURE.md) | System architecture: local processes, ports, the login path, and the video path. |
| Test cases | [docs/testing/TEST-CASES.md](docs/testing/TEST-CASES.md) | Test cases for login, console URLs, notices, accounts, members, provisioning, and security. |
| Test guide | [docs/testing/TEST-GUIDE.md](docs/testing/TEST-GUIDE.md) | How to run offline scripts, type checks, Compose checks, and live database gates. |

## Architecture

```mermaid
flowchart TB
  PC["Platform Console :5174"] --> PA["Platform API :8001"]
  PA --> C["CommonDB: authority + outbox"]
  C --> D["Dispatcher"]
  D --> PR["Private provisioner"]
  PR --> T["TenantDB: projection + media metadata"]
  TC["Tenant Console :5173"] --> TA["Tenant API :8002"]
  TA --> T
  GW["Site gateway + FFmpeg"] --> MT["MediaMTX"]
  MT -->|"WHEP / WebRTC"| TC
  MT --> R["Recorder + MinIO"]
  R --> T
```

The Platform dispatcher reads **only CommonDB**. It POSTs an authenticated event to the private Tenant provisioner, which reads **only TenantDB**. The outbox and inbox use durable IDs; a retry can safely deliver the same event. A tenant/site starts `provisioning`; the Tenant API exposes it only after the activation event is acknowledged. A failed operation remains visible and retryable. Report totals are copied back as timestamped rollups, never joined across databases; the console marks old telemetry as stale.

### Technology and processes

| Process | Pinned stack and responsibility | Database login |
| --- | --- | --- |
| `platform-api` | Python 3.12, FastAPI 0.115, Pydantic, psycopg 3 pool, PyJWT; OIDC Platform audience, guarded Platform SQL functions | `platform_api` → CommonDB |
| `platform-dispatcher`, `report-projection` | Python/httpx; durable outbox and retry, separate rollup poll | `common_dispatcher` → CommonDB |
| `tenant-provisioner` | Private FastAPI HTTP, shared secret, restricted SQL functions and idempotent inbox | `tenant_provisioner` → TenantDB |
| `tenant-api` | FastAPI, forced PostgreSQL RLS, OIDC Tenant audience, cameras/policy/quota/playback/billing | `tenant_api` → TenantDB |
| `media-api` | Private callbacks for MediaMTX, gateway, publisher and metering | `media_runtime` → TenantDB |
| `media-controller`, `recorder`, `quota-alerts`, `reconciliation` | Placement, object upload/checksum/retention, quota alerts, ledger drift | `tenant_worker` → TenantDB; BYPASSRLS, never used by an API |
| `gateway`, `demo-publisher` | FFmpeg RTSP input and local test source; copy compatible H.264, transcode changed FPS/size | Private media API, not CommonDB |
| `tenant-console`, `platform-console` | React 19, TypeScript 5.9, Vite 7; separate mode bundles and OIDC clients | Their own API only |
| Supporting | PostgreSQL 17.6 **two instances**, Redis route rate limit, Keycloak OIDC, MediaMTX WHEP/WebRTC, MinIO S3, Prometheus | Redis is not an authority store |

The Compose databases share a private container network, have distinct named volumes and passwords, and publish no PostgreSQL host port. The private provisioner and media API publish no host port. Local Compose secrets come from a gitignored `.env`. Stage and product load passwords and signing keys from a `.env` file on the server (`MTVP_ENV_FILE`). See [environments](docs/deploy/ENVIRONMENTS_AND_DOCKER.md).

### Source ownership

| Path | Responsibility |
| --- | --- |
| `backend/shared/` | DB transactions, OIDC verification, route grants, config validation, error contract |
| `backend/platform/` | CommonDB routes, including subscriptions and the OIDC admin adapter |
| `backend/tenant/` | TenantDB routes, payments, route cutoffs, reconciliation read |
| `backend/media/` | Private transport callbacks and usage ingest |
| `backend/workers/` | `common_outbox`, `report_projection`, `tenant_inbox`, `quota_alerts`, `reconciliation` |
| `database/commondb/`, `database/tenantdb/` | Independent schema, roles, and authority functions |
| `contracts/openapi/`, `frontend/src/generated/` | Exported OpenAPI and the generated TypeScript clients |
| `frontend/src/apps/platform/`, `frontend/src/apps/tenant/` | Separate pages and feature modules |
| `frontend/src/shared/` | Session, layout, UI, path guard, and validation |
| `gateway/`, `media-controller/`, `recorder/`, `operations/` | Site connector, placement, recording lifecycle; quota worker shim |
| `deploy/config/`, `deploy/secrets/` | Non-secret environment files and the server secret name list |
| `infra/compose/` | Local two-database Compose |
| `tests/`, `docs/` | Offline and live checks; design notes for the database, backend, frontend, and deploy |

The shared TypeScript `request(area, path, token, method, body)` denies cross-console path prefixes; each app imports its own `apps/*/api` adapter. Backend `InputModel` rejects unknown fields, validates types/lengths, and emits shared `error.code/message/fields`, `request_id` and `X-Request-ID`. UI validation helps forms; JWT, SQL functions and RLS enforce access. Success payloads remain route-specific DTOs.

## Database ownership and permissions

Logical ERD, physical columns, and the normalized table catalog are in [Database design](docs/database/DATABASE_DESIGN.md): [CommonDB and TenantDB ERD](docs/database/DATABASE_DESIGN.md#logical-erd), [physical schema](docs/database/DATABASE_DESIGN.md#physical-schema), and [table catalog](docs/database/DATABASE_DESIGN.md#table-catalog).

| Database | Authoritative tables | Important functions and access |
| --- | --- | --- |
| **CommonDB** | `platform_users`, `platform_tenant_assignments`, `platform_audit_events`, `tenants`, `sites`, `plans`, `platform_operations`, `platform_outbox`, `tenant_report_rollups` | `platform_role`, `platform_save_account`, `platform_assign_tenant`, `platform_create_tenant`, `platform_add_site_manager`, `platform_operation`, `platform_tenant_stats`; Platform API has function EXECUTE, no table SELECT |
| **TenantDB** | `tenants`, `sites`, `plans` **read-only projections**, `provision_inbox`, `tenant_memberships`, `tenant_site_grants`, `cameras`, `camera_health`, `camera_events`, `gateway_agents`, `recording_events`, `recordings`, `tenant_policies`, `usage_events`, `usage_balances`, `invoices`, `alerts`, `audit_events`, `media_nodes`, `camera_assignments` | `tenant_apply_provision` and `tenant_report_rollups` private EXECUTE; Tenant API uses transaction-local subject/tenant and forced RLS; platform data tables do not exist here |

There are no cross-database foreign keys, joins, or distributed transactions. CommonDB is authoritative for tenant/site identity, plan version and Platform assignments; TenantDB projections are updated by event ID and activate only after staging. Keep plan versions immutable. A platform manager creates accounts with a username and email. Keycloak stores the password and the API returns it once. Assigning an operator grants tenant IDs to that account. A single TenantDB instance is the pilot; per-tenant database sharding would require an explicit registry and migration plan.

| Console | Role code | Scope |
| --- | --- | --- |
| Platform | 1 Manager | All tenants; creates Operators and grants/revokes their tenant IDs |
| Platform | 2 Operator | Assigned tenants only; creates a tenant and its first site Manager, or a site Manager in an assigned tenant |
| Tenant | 1 Manager | Granted sites; delegates a subset to Operator/Viewer/Billing |
| Tenant | 2 Operator | Granted-site cameras, live/playback/alerts |
| Tenant | 3 Viewer | Granted-site read-only video/health |
| Tenant | 4 Billing | Granted-site usage, no video; entire-site grant set required for a tenant-wide invoice |

Role numbers are **domain-specific SMALLINT**, so `2` means Platform Operator in CommonDB and Tenant Operator in TenantDB; Billing is `4`. API responses use role names. Platform assignment never grants TenantDB membership or video access. Changing a site grant is checked on each API/media authorization. Suspensions, billing payment settlement and per-tenant DB sharding are future operations, not implied by this model.

### API and data flow

| API | Primary tables/functions |
| --- | --- |
| Platform `GET /api/v1/platform/me`, `/overview`, `/tenants` | `platform_role`, `platform_tenant_stats`, audited CommonDB rollups |
| Platform `GET /api/v1/platform/operators`, assignment routes | `platform_users`, `platform_tenant_assignments`, audit functions |
| Platform `POST /api/v1/platform/tenants`, `POST .../site-managers` | Returns **202**, `operation_id`, `provisioning`; writes canonical IDs and `platform_outbox` only |
| Platform `PUT /api/v1/platform/tenants/{id}/subscription`, `GET /api/v1/platform/plans` | `platform_set_subscription`, `platform_list_plans`, outbox kind `subscription.change` |
| Platform `POST /api/v1/platform/accounts`, `POST /api/v1/platform/tenants/provision` | Keycloak user plus CommonDB username, email and status; password is not stored |
| Platform `GET /api/v1/platform/operations/{id}` | Assignment-filtered CommonDB operation state and error |
| Private `POST /internal/provision`, `GET /internal/report-rollups` | Restricted provisioner; `tenant_apply_provision` and `tenant_report_rollups` |
| Tenant `GET /api/v1/tenant/me`, `/api/v1/plans`, `GET /api/v1/tenants/{id}/sites` | Active projections and scoped membership/site grants |
| Tenant `/api/v1/tenants/{id}/cameras`, `/members`, `/policy`, `/simulate` | Camera/site RLS, plan snapshot, versioned policy and grants |
| Tenant `/route`, `/route/revoke`, `/recordings`, `/alerts`, `/usage`, `/invoices`, `/payments`, `/reconciliation` | Route grant and cutoff, MinIO manifests, ledger, payments, drift findings |
| Private media `/internal/mediamtx/auth`, `/internal/gateways/...`, `/internal/publishers/...`, `/internal/usage` | Media rights, health and idempotent metering in TenantDB |

OpenAPI: [Platform API](http://127.0.0.1:8001/docs), [Tenant API](http://127.0.0.1:8002/docs). Redis gates short-lived WHEP route issuance; MediaMTX rechecks authorization at the private callback. Recorded MP4 byte ranges currently pass through Tenant API. The frontend dynamically displays 1/4/9/16 visible WebRTC tiles and tears down peers on unmount; browser decode and high-scale resources must be measured.

## Run and test on Linux and macOS (bash)

From the repository root, with Docker, Docker Compose, Python 3.12+ and Node/npm installed. Start Docker first. If `docker info` cannot reach the engine, set `DOCKER_HOST` to that engine's socket.

```bash
docker info --format '{{.OSType}}'   # linux
if [ ! -f .env ]; then python3 infra/compose/create_env.py; fi
python3 infra/compose/create_env.py --upgrade
docker compose --env-file .env -f infra/compose/compose.yaml config --quiet
docker compose --env-file .env -f infra/compose/compose.yaml run --build --rm --no-deps demo-publisher python -m gateway.fixtures.generate_samples
docker compose --env-file .env -f infra/compose/compose.yaml up -d --build
docker compose --env-file .env -f infra/compose/compose.yaml ps -a
docker compose --env-file .env -f infra/compose/compose.yaml logs --tail=100 common-bootstrap tenant-bootstrap common-seed tenant-seed platform-dispatcher tenant-provisioner platform-api tenant-api
```

Open **Platform Console** at <http://127.0.0.1:5174> and **Tenant Console** at <http://127.0.0.1:5173>. Sign in with a username or email on the console that owns the account. Fixture usernames are in `infra/compose/keycloak/orbro-platform-realm.json`. In Accounts, provision a tenant with a manager username and email. The API starts provisioning and shows a one-time password. Only after activation does that manager see the new tenant and site in Tenant Console. The seeded demo has four file publishers, one gateway-fed fixture and one intentionally offline restricted-site camera. Test on an isolated development machine: the fixture uses local passwords and is not an internet-facing deployment.

For offline tests, install `backend/requirements.txt` in a venv and run from the root:

```bash
python3 tests/unit/test_control_plane.py
python3 tests/unit/test_consoles.py
python3 tests/unit/test_role_boundaries.py
python3 tests/unit/test_phase_cde.py
python3 tests/unit/test_provisioning.py
python3 tests/contract/test_api.py
cd frontend && npm ci && npm run build:platform && npm run build:tenant && cd ..
```

Vite 7 needs Node 20.19 or newer for those builds. On Node 18, `npx tsc -b` in `frontend/` still checks TypeScript.

Then run the **live database gates** with each service's own credentials:

```bash
docker compose --env-file .env -f infra/compose/compose.yaml exec platform-api python tests/security/check_platform_db.py
docker compose --env-file .env -f infra/compose/compose.yaml exec tenant-api python tests/security/check_rls.py
docker compose --env-file .env -f infra/compose/compose.yaml exec tenant-provisioner python tests/security/check_provisioner_db.py
```

For an end-to-end tenant creation use `tests/integration/provision_tenant.py` with `PLATFORM_TOKEN`, `MANAGER_TOKEN` and matching `MANAGER_SUBJECT`. `docker compose ... down` stops services and **preserves** database and video volumes. Do not use `-v` if you want to keep data.

## Run and test on Windows (PowerShell)

From the repository root, with Docker Desktop Linux engine, Docker Compose, Python 3.12+ and Node/npm installed:

```powershell
docker info --format '{{.OSType}}'   # linux
if (-not (Test-Path .env)) { python infra/compose/create_env.py }
python infra/compose/create_env.py --upgrade
docker compose --env-file .env -f infra/compose/compose.yaml config --quiet
docker compose --env-file .env -f infra/compose/compose.yaml run --build --rm --no-deps demo-publisher python -m gateway.fixtures.generate_samples
docker compose --env-file .env -f infra/compose/compose.yaml up -d --build
docker compose --env-file .env -f infra/compose/compose.yaml ps -a
docker compose --env-file .env -f infra/compose/compose.yaml logs --tail=100 common-bootstrap tenant-bootstrap common-seed tenant-seed platform-dispatcher tenant-provisioner platform-api tenant-api
```

Open **Platform Console** at <http://127.0.0.1:5174> and **Tenant Console** at <http://127.0.0.1:5173>. Sign in with a username or email on the console that owns the account. Fixture usernames are in `infra/compose/keycloak/orbro-platform-realm.json`. In Accounts, provision a tenant with a manager username and email. The API starts provisioning and shows a one-time password. Only after activation does that manager see the new tenant and site in Tenant Console. The seeded demo has four file publishers, one gateway-fed fixture and one intentionally offline restricted-site camera. Test on an isolated development machine: the fixture uses local passwords and is not an internet-facing deployment.

For offline tests install `backend/requirements.txt` in a venv and run from the root:

```powershell
python tests/unit/test_control_plane.py
python tests/unit/test_consoles.py
python tests/unit/test_role_boundaries.py
python tests/unit/test_phase_cde.py
python tests/unit/test_provisioning.py
python tests/contract/test_api.py
cd frontend; npm ci; npm run build:platform; npm run build:tenant; cd ..
```

Then execute the **live database gates**, with the service's own credentials:

```powershell
docker compose --env-file .env -f infra/compose/compose.yaml exec platform-api python tests/security/check_platform_db.py
docker compose --env-file .env -f infra/compose/compose.yaml exec tenant-api python tests/security/check_rls.py
docker compose --env-file .env -f infra/compose/compose.yaml exec tenant-provisioner python tests/security/check_provisioner_db.py
```

For an end-to-end tenant creation use `tests/integration/provision_tenant.py` with `PLATFORM_TOKEN` (Platform Manager/Operator), `MANAGER_TOKEN` (Tenant API audience) and matching `MANAGER_SUBJECT` environment variables. It creates a disposable tenant, polls its operation and checks TenantDB membership/site access. Run existing cross-tenant, media auth, outage and load scripts described in [tests/README.md](tests/README.md). Capture raw CPU/RSS, FPS, latency and object metrics before claiming performance. `docker compose ... down` stops services and **preserves** database/video volumes; do not use `-v` if you want to keep data.

**Existing v0.3 data is not migrated automatically.** The two new volumes are empty and the old `platform_pgdata` Docker volume is left untouched. Back up the old stack and rehearse a separate data transfer/cutover before pointing users at v0.4; see [migration plan](docs/MIGRATION_TWO_DATABASES.md). The present SQL bootstrap is for fresh development databases, not an in-place production migration.

## Status and next work

This repository is a single-host development and integration reference. Platform Console and Tenant Console can sign in with a username or email. Accounts, tenant provisioning, camera viewing, recording, and billing checks are in the current build. It is not a measured large-fleet deployment.

Next work:

- Optimize the APIs.
- Optimize video stream processing.
- Improve the UI so people can use it more easily.
- Integrate AI in the Tenant Console.

## License

This project's own source code and documentation are licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Thanhth. See [NOTICE](NOTICE).

Third-party software used by the platform, including Keycloak, MediaMTX, FFmpeg, MinIO, PostgreSQL, and the frontend packages, stays under each project's own license.
