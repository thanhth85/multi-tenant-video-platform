# Multi-Tenant Video Surveillance Platform — v0.3 reference

This repository is a **single-host development and integration reference** for phases A–E. It is not a validated 100-tenant / 100,000–500,000-camera deployment. A site gateway reads RTSP cameras; MediaMTX serves WebRTC live media; completed fMP4 segments are indexed in PostgreSQL and uploaded to MinIO. The Platform and Tenant control planes now have separate API processes, OIDC audiences, database logins and React console processes. See [REPORT.md](REPORT.md) for measured evidence and production gaps.

## System paths

~~~mermaid
flowchart TB
  P["Platform Console :5174"] --> PA["Platform API :8001"]
  PA --> PF["Audited provisioning and reports"]
  PF --> DB["PostgreSQL"]
  T["Tenant Console :5173"] --> TA["Tenant API :8002"]
  TA --> DB
  TA --> RD["Redis route limit"]
  G["Site gateway + FFmpeg"] --> MI["Private media API"]
  MI --> DB
  G --> MT["MediaMTX"]
  MT --> MI
  MT -->|"WHEP/WebRTC"| T
  MT --> RE["Recorder"]
  RE --> DB
  RE --> OB["MinIO"]
~~~

Platform API cannot serve camera CRUD, media routes or video. Tenant API cannot serve Platform management. A third, **unpublished** media API accepts MediaMTX, gateway, publisher and metering callbacks; it has its own DB login. Media packets go from MediaMTX to the browser, while the Tenant API still proxies authorized recorded MP4 byte ranges. The source publisher fixture is only for reproducible local tests.

### Technology and separate processes

| Layer / process | Technology | What it owns |
| --- | --- | --- |
| Platform API | Python 3.12, FastAPI 0.115.12, Pydantic, Uvicorn, psycopg 3, psycopg_pool | Platform OIDC, tenant assignments, provisioning, reports; host port 8001 |
| Tenant API | Same Python stack, separate Uvicorn process and DB login | Memberships, site-scoped cameras, route grants, policies, usage, playback, billing; host port 8002 |
| Media API | Same Python stack, private Compose process | MediaMTX HTTP auth, gateway config/health, publisher heartbeat and usage ingest; no host port |
| Platform / Tenant Console | React 19.2, TypeScript 5.9, Vite 7.1; separate dev processes/build modes | Platform port 5174, Tenant port 5173; same host name, different ports |
| Identity / access | Keycloak 26.8.2 OIDC authorization code + PKCE, JWT signature/issuer/audience checks | Two web clients and distinct platform-api / tenant-api audiences; PostgreSQL role and site grants are checked on each request |
| Metadata / quota | PostgreSQL 17.6, distinct application DB users, transaction-local subject/tenant, forced RLS | Tenants, memberships, camera metadata/health, recording manifests, policy versions, ledger and invoices |
| Hot state | Redis 7.4.5 | Rate limit for WHEP route issuance; not the source of truth for entitlements |
| Media ingest | MediaMTX 1.21.4, FFmpeg site gateway and demo publishers | RTSP input; default compatible gateway source is copied with -c:v copy. Changed FPS/size uses fps/scale + libx264 encode |
| Media output / storage | MediaMTX WHEP/WebRTC and fMP4; recorder + MinIO S3 API | Browser live stream; finalized segments, SHA-256, MinIO object and PostgreSQL manifest; no Python MJPEG decoder loop |
| Control / monitoring | media-controller, recorder, gateway, operations, Prometheus 3.6 | One-node assignment/lease, upload/retention, watchdog/health, quota alerts, metrics scrape |

The gateway runs an FFmpeg process per site camera (16 by default in this Compose stack). The four file publishers run separately; the controller, recorder and operations have their own processes. The privileged platform_worker database login has BYPASSRLS and is confined to background workers; neither user-facing API uses it. Development credentials and Keycloak fixture passwords must not be used on a public network.

### Source tree

| Directory | Main responsibility |
| --- | --- |
| backend/ | platform_main, tenant_main, media_main entrypoints; shared validation/error contract, domain, DB pools and API routers |
| frontend/src/app, shared, features/ | PKCE, role navigation, typed client, common input checks; separate Platform and Tenant feature screens |
| gateway/ | Site RTSP probe/publish/watchdog, local camera credentials, private demo fixture |
| media-controller/ | Media node placement, assignment lease and epoch |
| recorder/ | fMP4 discovery, checksum, upload, manifest, ledger and retention |
| operations/ | Advisory quota/anomaly alerts |
| infra/compose/ | One-host integration services, PostgreSQL bootstrap/fixture, Keycloak realm, MediaMTX and Prometheus |
| infra/deploy/ | Staging network/backup examples; not a production multi-node release |
| tests/ | Unit, API contract, live DB privilege/RLS, cross-console, chaos and bounded API load checks |
| docs/ | Design decisions, detailed data/frontend boundaries, runbooks, SLO, capacity/pricing and AI usage |

## Roles, site grants and data ownership

| Console | Code in PostgreSQL | Role | Scope |
| --- | --- | --- | --- |
| Platform | 1 | Manager | All tenant reports; create Platform Operators and assign/revoke their tenants |
| Platform | 2 | Operator | Reports only for assigned tenants; create tenant/first site Manager; add site Manager only for assigned tenants |
| Tenant | 1 | Manager | Cameras/video only at assigned sites; delegates a subset of their sites to Operator, Viewer or Billing |
| Tenant | 2 | Operator | Assigned sites: camera operations, alerts and live/playback |
| Tenant | 3 | Viewer | Assigned sites: live, playback and read-only health |
| Tenant | 4 | Billing | Assigned-site usage, no video; invoice and whole-tenant policy operations require grants for **every** site |

Roles are SMALLINT in PostgreSQL and human-readable strings in API responses. Tenant Manager is created for a site by an assigned Platform Operator. Tenant Manager cannot create another Manager, a site, or widen another user's site grants. A user with both console roles needs separate audience-specific tokens; Platform membership alone never grants video. Tenant-wide invoice/plan mutation is denied when the caller lacks a grant on any site. A camera must belong to a site. Media authorizations recheck site grants even if a WHEP route token was issued earlier. Stored Keycloak OIDC subjects must already exist: these APIs **assign permissions to identities**, and do not create Keycloak accounts.

PostgreSQL is one cluster/database, **not** a database per console. Platform API has no SELECT on camera/recording tables and calls narrow audited SECURITY DEFINER functions. Tenant API has RLS on tenant and site data. Media API has a separate login limited to the internal endpoint tables. PostgreSQL worker credentials must stay on private worker processes. Database pools are separated by process; the named write/read/ledger pools are configurable via DATABASE_URL, DATABASE_READ_URL and DATABASE_LEDGER_URL, but all point to one primary by default. Neither a replica nor multi-DB writes are validated.

### Request → database/media flows

1. **Platform provision:** Platform browser gets platform-api audience token → Platform API checks platform_users → an audited function writes tenants, sites, tenant_memberships, tenant_site_grants, initial tenant_policies, usage_balances and the creator's platform_tenant_assignments in **one transaction**. Manager can delegate an existing tenant to another Operator. Operator reports filter at the SQL function on each request.
2. **Tenant access:** Tenant browser gets tenant-api audience token → Tenant API reads tenant_memberships and sets app.subject/app.tenant_id inside its DB transaction → PostgreSQL RLS filters cameras, sites, recordings and alerts by tenant and site grants. The browser receives only data it can use.
3. **Live media:** Tenant API checks camera + site and active camera_assignments/media_nodes, rate-limits with Redis, returns a short-lived WHEP grant → browser calls MediaMTX directly → MediaMTX asks private media API to validate token, tenant membership and current site grant. Changing page closes the WebRTC peer.
4. **Ingest/record:** Gateway polls private media API for site cameras and heartbeat; FFmpeg copies compatible RTSP or decodes/scales/encodes if FPS/size changes → MediaMTX receives RTSP and writes fMP4 → recorder uploads to MinIO, then commits recordings + usage_events/usage_balances. The operations worker reads ledger/health and writes advisory alerts.
5. **Playback/billing:** Tenant API checks site grant before listing/streaming recorded MP4 from MinIO. Billing reads only permitted usage events; an invoice or tenant-wide policy change additionally requires every site grant.

### Public and private API map

All routes live in the separate OpenAPI pages at http://127.0.0.1:8001/docs and http://127.0.0.1:8002/docs. The table groups routes with the same authority and DB access; {tenant_id}, {camera_id}, {site_id}, {subject} and {month} are path parameters.

| Process | Route(s) | Main read/write tables or integration |
| --- | --- | --- |
| Platform | GET /api/platform/config, /me | OIDC config; platform_role() → platform_users |
| Platform | GET /api/platform/overview, /tenants | platform_tenant_stats() → tenants, plans, platform_tenant_assignments, cameras, camera_health; platform_audit_events |
| Platform | GET/POST /api/platform/operators | platform_users, platform_tenant_assignments, platform_audit_events; Manager only |
| Platform | PUT/DELETE /api/platform/operators/{subject}/tenants/{tenant_id} | platform_tenant_assignments, platform_audit_events; Manager only |
| Platform | POST /api/platform/tenants | tenants, sites, tenant_memberships, tenant_site_grants, tenant_policies, usage_balances, platform_tenant_assignments, platform_audit_events |
| Platform | POST /api/platform/tenants/{tenant_id}/site-managers | sites, tenant_memberships, tenant_site_grants, platform_audit_events |
| Tenant | GET /api/tenant/config, /me | OIDC config, tenant_memberships, tenants |
| Tenant | GET /api/plans; GET/PUT /api/tenants/{tenant_id}/policy; POST /simulate | plans, tenants, tenant_policies; full-site scope for policy write |
| Tenant | GET /api/tenants/{tenant_id}/summary, /health-summary, /subscription | plans, cameras, sites, camera_health; global camera count through guarded function |
| Tenant | GET/POST /api/tenants/{tenant_id}/cameras; PUT/DELETE /cameras/{camera_id} | cameras, sites, plans, camera_events, audit_events; RLS filters sites |
| Tenant | GET /cameras/{camera_id}/events; POST /publisher-credential | cameras, camera_events, publisher_credentials; one-time secret returned with no-store |
| Tenant | GET/PUT/DELETE /api/tenants/{tenant_id}/members... | tenant_memberships, tenant_site_grants, audit_events |
| Tenant | GET /api/tenants/{tenant_id}/sites; POST /sites/{site_id}/gateways | sites, gateway_agents, audit_events |
| Tenant | GET /api/tenants/{tenant_id}/cameras/{camera_id}/route | cameras, camera_assignments, media_nodes; Redis; signed WHEP route |
| Tenant | GET/POST /api/tenants/{tenant_id}/alerts..., /recording-events | alerts, cameras, recording_events |
| Tenant | GET /api/tenants/{tenant_id}/recordings...; PUT /legal-hold | recordings, cameras, MinIO, audit_events |
| Tenant | GET /api/tenants/{tenant_id}/usage, /invoice-preview, /invoices; POST /invoices/{month}/close | usage_events, plans, tenant_policies, invoices, audit_events; whole-tenant scope for invoice |
| Private media | POST /internal/mediamtx/auth | tenant_memberships, cameras, sites, gateway_agents, publisher_credentials; current grant check |
| Private media | GET/POST /internal/gateways/{tenant_id}/{gateway_id}/...; POST /internal/publishers/.../heartbeat | gateway_agents, cameras, camera_health, camera_events, recording_events |
| Private media | POST /internal/usage | tenants, tenant_policies, usage_events, usage_balances; secret and idempotency key |

Server inputs use strict Pydantic InputModel: unknown fields are rejected, strings trimmed, lengths/types constrained. Both FastAPI processes return the **same error shape**: HTTP 4xx JSON with error.code, error.message, optional error.fields, request_id and X-Request-ID header. Successful resource bodies retain the documented per-route shape (e.g. cameras array + total, or a created id); the shared TypeScript API client parses errors and reports request IDs, and the shared frontend contracts validate critical form fields and identity/config responses. A UI check is never a replacement for API/DB authorization. Internal MediaMTX callback payloads follow the upstream protocol and intentionally have a different request schema.

## Run the Compose integration stack on Windows

Run from the repository root, such as D:/app. Requirements: Docker Desktop **Linux engine running**, Docker Compose, Python 3.12+; Node.js/npm for a local frontend build. Ports 5173, 5174, 8001, 8002, 8080, 8554, 8889, 8189/UDP, 9001 and 9090 must be free. The internal media API and DB/Redis ports are not published.

~~~powershell
Set-Location D:/app
Test-Path ./infra/compose/compose.yaml
docker info --format '{{.OSType}}'  # must print linux
if (-not (Test-Path ./.env)) { python ./infra/compose/create_env.py }
if (Test-Path ./.env) { python ./infra/compose/create_env.py --upgrade }
docker compose --env-file .env -f infra/compose/compose.yaml config --quiet
docker compose --env-file .env -f infra/compose/compose.yaml run --build --rm --no-deps demo-publisher python -m gateway.fixtures.generate_samples
docker compose --env-file .env -f infra/compose/compose.yaml pull minio
docker compose --env-file .env -f infra/compose/compose.yaml up -d --build
docker compose --env-file .env -f infra/compose/compose.yaml ps -a
docker compose --env-file .env -f infra/compose/compose.yaml logs --tail=100 db-bootstrap demo-seed platform-api tenant-api media-api mediamtx gateway recorder
~~~

The sample generator should leave sample1.mp4…sample4.mp4 in videos/. db-bootstrap and demo-seed should exit 0. Four file publisher cameras and a fifth gateway camera stream; a **sixth intentionally offline camera at a restricted site** tests within-tenant isolation. Check:

~~~powershell
Invoke-RestMethod http://127.0.0.1:8001/readyz
Invoke-RestMethod http://127.0.0.1:8002/readyz
docker compose --env-file .env -f infra/compose/compose.yaml exec tenant-api python tests/security/check_rls.py
docker compose --env-file .env -f infra/compose/compose.yaml exec platform-api python tests/security/check_platform_db.py
~~~

The local development realm contains the following sample identities only:

| Username | Password | Access |
| --- | --- | --- |
| platform | pilot-platform-change-me | Platform Manager; all tenants |
| platform-operator | pilot-platform-operator-change-me | Platform Operator; assigned demo-a only |
| alice | pilot-alice-change-me | Tenant Manager; all demo-a sites |
| site-manager | pilot-site-manager-change-me | Tenant Manager; restricted demo-a site only |
| bob | pilot-bob-change-me | Tenant Manager; demo-b site only |
| operator / viewer / billing | pilot-operator-change-me / pilot-viewer-change-me / pilot-billing-change-me | demo-a operational/view/billing roles; Billing has all sites but no video |

Open **Platform Console** at http://127.0.0.1:5174 and **Tenant Console** at http://127.0.0.1:5173. Log in with the corresponding OIDC sample account; the two web clients request different token audiences. On Platform Administration a Manager can register an existing OIDC subject as Operator, grant/revoke tenant IDs, and create a tenant with its first site Manager. An assigned Platform Operator can create a new tenant and appoint Managers for additional sites of assigned tenants. In Tenant Console, Manager can delegate Operator/Viewer/Billing to selected sites in Members, enroll a gateway on an assigned site and register its camera. Live wall shows 1/4/9/16 visible tiles; route and playback endpoints independently enforce site grants. Use separate browser profiles when comparing roles because the identity provider can reuse SSO sessions. Pilot Sign out clears only the in-memory token, not the Keycloak session.

For a physical RTSP source, register a URL without embedded credentials and select an assigned site. The site gateway stores optional camera credentials in its own protected file keyed by camera UUID, configured with GATEWAY_CREDENTIALS_FILE; nested RTSP paths such as /Streaming/Channels/101 are accepted. Registration alone never starts a publisher. New sites and their first Tenant Manager are provisioned by an assigned Platform Operator; the Tenant Manager can enroll a site gateway. FPS/size changes increment config_revision and the gateway restarts that camera's FFmpeg worker. A disconnected source retries with watchdog/backoff; connected health means source output progressed, not that a browser decoded a frame.

### Existing v0.2 data

The bootstrap contains a bounded conversion for the earlier **PostgreSQL text roles**, but no live old-volume migration was executed in this workspace. Before touching an existing volume, back it up and rehearse with a **new Compose project name and its own named volumes**; do not use down -v. Run create_env.py --upgrade to add the three new database passwords without replacing existing secrets. Stop the old stack, then start a separate project (for example add -p video-v03 to each Compose command), run the RLS/role tests and inspect data before a cutover. Old cameras with no site require explicit site assignment/grants; the API fails closed for them. A brand-new project is the reproducible test path. Keycloak fixture imports in Compose are development-only, not an identity migration mechanism.

To stop and keep the camera settings, invoices, recording objects and event history, run:

~~~powershell
docker compose --env-file .env -f infra/compose/compose.yaml down
~~~

Do **not** add -v unless you deliberately want to delete the named volumes.

## Verification

~~~powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r ./backend/requirements.txt
./.venv/Scripts/python.exe ./tests/contract/test_api.py
./.venv/Scripts/python.exe ./tests/unit/test_control_plane.py
./.venv/Scripts/python.exe ./tests/unit/test_consoles.py
./.venv/Scripts/python.exe ./tests/unit/test_phase_cde.py
./.venv/Scripts/python.exe ./tests/unit/test_role_boundaries.py
Push-Location ./frontend
npm ci
npm run build:tenant
npm run build:platform
Pop-Location
~~~

Live checks require Docker and **separate, fresh tokens from both browser consoles**. In DevTools → Network, copy the Authorization bearer token from /api/platform/me or /api/tenant/me into local PowerShell environment variables. Avoid storing tokens in scripts/logs. Then run:

~~~powershell
$env:PLATFORM_TOKEN = Read-Host 'Platform Manager token'
$env:PLATFORM_OPERATOR_TOKEN = Read-Host 'Platform Operator token'
$env:ALICE_TOKEN = Read-Host 'Alice token'
$env:BOB_TOKEN = Read-Host 'Bob token'
$env:OPERATOR_TOKEN = Read-Host 'Tenant Operator token'
$env:VIEWER_TOKEN = Read-Host 'Viewer token'
$env:BILLING_TOKEN = Read-Host 'Billing token'
$env:SITE_MANAGER_TOKEN = Read-Host 'Restricted Site Manager token'
./.venv/Scripts/python.exe ./tests/integration/check_console_roles.py
./.venv/Scripts/python.exe ./tests/integration/check_tenant_api.py
./.venv/Scripts/python.exe ./tests/integration/check_platform.py
./.venv/Scripts/python.exe ./tests/integration/check_recording.py
./.venv/Scripts/python.exe ./tests/chaos/interrupt_source.py
./.venv/Scripts/python.exe ./tests/load/api_load.py --requests 200 --concurrency 16
Remove-Item Env:PLATFORM_TOKEN,Env:PLATFORM_OPERATOR_TOKEN,Env:ALICE_TOKEN,Env:BOB_TOKEN,Env:OPERATOR_TOKEN,Env:VIEWER_TOKEN,Env:BILLING_TOKEN,Env:SITE_MANAGER_TOKEN
~~~

The private media callback security harness must run **inside the Compose network** with temporary test tokens, not by publishing media-api to the host. API load does not measure media throughput; browser WHEP decoding, recorder/MinIO, multi-node failover and a real PostgreSQL upgrade need separate live evidence. See [deployment test gates](docs/DEPLOYMENT_TEST_PLAN.md), [SLO](docs/SLO.md) and [capacity assumptions](docs/CAPACITY_AND_PRICING.md).

### Troubleshooting

| Symptom | Check |
| --- | --- |
| Docker Desktop Linux named pipe missing | Start Docker Desktop, verify docker info reports linux before any Compose operation. |
| db-bootstrap exits 2 / PostgreSQL password authentication failed | Existing DB volume retains its original admin password. Recover the matching .env or reset the password interactively in the local container; never delete volumes to solve this. |
| db-bootstrap exits 3 | Inspect the exact SQL error in db-bootstrap logs; the schema update has not passed a live old-volume rehearsal here. |
| Identity returns 401 | Check which console issued the token: platform-api versus tenant-api audience, issuer, expiry and imported Keycloak realm. |
| Identity returns 403 or camera returns 404 | Check actual operator tenant assignment, tenant membership and site grants; do not assume a visible menu grants access. |
| Stream not found / empty WHEP tile | Check the file publisher, site gateway, media-api and MediaMTX logs; inspect assignment lease and camera health separately. |
| Missing segment | Check recorder/MinIO and policy mode/retention; video upload and metadata are separate steps. |

The MinIO development image is cgr.dev/chainguard/minio:latest. Pin a verified digest for controlled deployments. The SQL schema bootstrap is not a production migration framework. Recording retention, quota and invoice close remain advisory/pilot implementations, and the site gateway's one-FFmpeg-per-camera design is not a 500,000-camera capacity claim.
