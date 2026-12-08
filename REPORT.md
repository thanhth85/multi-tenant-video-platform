# Multi-Tenant Video Surveillance Platform — technical report v0.3

**Review date:** 7 December 2026. **Scope:** phased A–E single-host development reference plus separate Platform/Tenant APIs and site-scoped roles. A live Compose stack, PostgreSQL migration of an existing volume and high-scale camera load **were not executed in this workspace**. The statements below distinguish code structure, offline checks and live gates.

## 1. Architecture and data path

~~~mermaid
flowchart TB
  PC["Platform Console"] --> PA["Platform API"]
  PA -->|"audited functions"| PG["PostgreSQL RLS + metadata"]
  TC["Tenant Console"] --> TA["Tenant API"]
  TA --> PG
  TA --> RL["Redis route limit"]
  CAM["RTSP camera"] --> GW["Gateway FFmpeg"]
  GW --> MT["MediaMTX origin"]
  MT -->|"WebRTC WHEP"| TC
  MT -->|"private auth"| MA["Media API"]
  GW --> MA
  MA --> PG
  MT --> REC["Recorder fMP4"]
  REC --> OB["MinIO objects"]
  REC --> PG
~~~

The site agent polls cameras for its site, reads RTSP and uses FFmpeg -c:v copy for a compatible 30 FPS 640×360 stream. A changed FPS/size uses FFmpeg fps/scale, libx264 and a new RTSP publication. The simulator is four separate file publishers plus one gateway-fed private RTSP fixture. MediaMTX terminates ingest, serves browser WHEP/WebRTC and writes local fMP4 segments. The recorder hashes completed files, uploads to MinIO, commits a PostgreSQL recording manifest and usage ledger, then applies retention. The browser closes peers when tiles disappear. The Tenant API checks signed WHEP route and site grants; the private Media API checks them again at MediaMTX authorization. Live bytes avoid the Python API; recorded MP4 byte ranges currently pass through the Tenant API.

### Separate runtime boundaries

| Runtime | Routes and database authority | Scaling characteristic |
| --- | --- | --- |
| Platform API | Platform reporting/operator assignment/tenant and first site Manager creation; platform_api DB role executes guarded functions, no direct media-table SELECT | Low-QPS provisioning/reporting; aggregate query is presently expensive |
| Tenant API | Tenant membership, sites/cameras, policy, quota, route, alerts, playback, invoice; tenant_api DB role subject/tenant context + forced RLS | Independently scale user/control requests; playback proxy consumes API I/O |
| Private Media API | MediaMTX auth, gateway config/health, publisher heartbeat, metering; media_runtime DB role, no host port | Independently scale publisher/transport callbacks |
| Media controller, gateway, recorder, operations | Independent long-running processes; worker role restricted to private network | Per-camera FFmpeg count and recorder/object PUT rate must be measured |

OIDC token audiences are distinct: platform-web requests platform-api; tenant-web requests tenant-api. Platform Manager (code 1) sees all tenants and creates/assigns Platform Operators (code 2); an Operator sees only assigned tenants and can create a tenant/first site Manager. Tenant Manager (code 1) receives site grants, creates only Operator (2), Viewer (3) and Billing (4) with a subset of own sites. The assignment SQL functions check current DB subject inside a transaction, so a React navigation control is never an authority. Billing can view usage for granted sites, while invoice close/read and tenant-wide policy mutation require every site. A user holding a signed media route loses read access after their grant is revoked because the private callback rechecks the current grant.

PostgreSQL uses a single cluster and separate least-privilege roles. Platform functions execute as the bootstrap owner after checking platform_users/assignments and append platform_audit_events; the tenant DB role has no direct access to those tables. Tenant/site RLS filters cameras, site list, events, recording manifests and media assignment. The media DB role handles the private ingest side; platform_worker retains BYPASSRLS only for separate jobs. This is a development role layout, not a tested production network/secret deployment. Keycloak accounts are created in the demo realm fixture; permission APIs attach existing OIDC subject IDs rather than provisioning accounts via the Keycloak Admin API.

For route-level schema/table mapping and shared request/response contract, see [README](README.md#public-and-private-api-map). The source structure is described in [backend boundaries](docs/BACKEND_DATA_ARCHITECTURE.md) and [React modules](docs/FRONTEND_ARCHITECTURE.md).

## 2. Core design choices and explicit limits

| Topic | Implemented behavior | Remaining gate |
| --- | --- | --- |
| Concurrency | One gateway FFmpeg process per configured site source, capped at 16 in Compose; worker processes and APIs separated | A 100,000–500,000-camera fleet requires sharding/edge placement, not this gateway process model |
| FPS / decoding | Copy at default-compatible profile; FPS/size change decodes and re-encodes that camera, then increments config_revision and restarts its worker | Copy is only possible when source codec/profile fits WebRTC clients; test source codecs and measured CPU |
| Browser live | 1/4/9/16 visible WebRTC tiles, tile-local retry and explicit peer/track cleanup | No adaptive sub-stream/main-stream switching, PTZ, measured glass-to-glass latency or browser 16-tile soak |
| Health state | FFmpeg progress heartbeat, connected/disconnected/reconnecting/decoder_stalled, eight-second watchdog/backoff; source reports stale after 12 seconds | A live source report does not prove browser decoding; inject RTSP, FFmpeg and browser faults separately |
| Hot settings | Camera revision and site gateway poll change just that camera | Live validation must verify the other camera process PIDs/uptimes do not change |
| Reporting | Manager global versus assigned Operator tenant stats; per-site RLS for Tenant data | platform_tenant_stats currently scans/aggregates all cameras on request; rollups and p95 query budget needed |
| Policy/quota | Plan camera limit, versioned recording policy, storage ledger and advisory thresholds | No hard storage reservation, late-event billing watermark, effective-date plan changes or tax/proration |
| Recording | Completed fMP4 checksum/manifest, object upload, legal hold and retention | Site video spool, object/manifest repair and tiered archive are not production complete |
| Monitoring | Prometheus for three APIs, MediaMTX, gateway, recorder, controller and operations | Alert routing/incident ownership, real workload dashboards and SLO measurements need live runs |
| Secret/recovery | Separate DB passwords, short-lived media routes, site-local RTSP secrets, backup/restore scripts | TLS, workload identity, secret manager, PITR, object replication and recovery drill |

### State and failure handling

1. Gateway sees FFmpeg exit or no advancing output for eight seconds, reports failure, terminates the process and retries with capped exponential backoff. MediaMTX path status and browser playback state remain separate signals.
2. A DB/Redis outage fails new authorization or route issuance; it must not silently grant media. Existing media sessions need revocation/expiry testing under network partitions.
3. Recorder upload is deterministic/idempotent at manifest and ledger level. An outage leaves completed local segments pending; the shared volume can fill up. Object/manifest inventory reconciliation is still required.
4. Controller lease expires after node loss and route issuance stops. Epoch fencing at publisher/recorder and real multi-origin failover remain a staging gate.
5. Increasing RSS is only a symptom; compare process RSS across stable workloads after restarts and investigate child processes and allocations before asserting a memory leak.

## 3. Evidence and measurement table

| Check / metric | Result in this workspace | What to run for acceptance |
| --- | --- | --- |
| API router separation, shared errors and strict input validation | Offline contract script PASS; Camera create requires site_id in Pydantic | Test each service with actual OIDC audiences in Compose |
| Tenant delegated site restriction and Platform Manager-only creation | Offline unit script PASS for forbidden site/role requests | Live PostgreSQL RLS and cross-site media callback test |
| Existing unit/contract source checks | PASS after code changes | Repeat on target Python 3.12/Docker versions |
| React/TypeScript builds | Tenant and Platform Vite build commands PASS, with separate console entry bundles | Browser login, tenant switch and WebRTC mount/unmount |
| SQL syntax and Compose YAML | pglast parses schema/functions; YAML parses | Run db-bootstrap and both DB-privilege scripts on PostgreSQL 17.6 |
| Number of simultaneous live streams / FPS / glass-to-glass latency | **Not measured here** | Run 4/16/32 live sources, measure per-camera FPS/latency and browser decode |
| CPU, GPU, RSS, NIC, object PUT/second | **Not measured here** | Capture Prometheus, host/process RSS, FFmpeg CPU, NIC and storage request rates |
| Source interruption, hot reload, old-volume migration | Harness/code supplied; **not executed here** | Run 15-second outage and one-camera FPS change; rehearse upgrade on copied DB volume |

At 2 Mbps 24/7, 100,000–500,000 cameras imply approximately 200–1,000 Gbps and 2.16–10.8 PB of source video each day before replicas/egress. This is arithmetic, not measured capacity. Ten-second segments at 500,000 continuously recording cameras imply ~50,000 completed segment objects per second. For 8→80 streams, the first bottleneck depends on codec and topology: FFmpeg CPU when transcoding, media origin network/buffers when copying, recorder/object writes, and browser decoder limits at 9/16 visible tiles. Measure each independently; the present Python process-per-camera and local spool architecture cannot establish 500,000-camera capacity.

## 4. Rollout and acceptance sequence

1. Bootstrap a fresh Compose project. Confirm separate service ports, DB logins, OIDC audiences and that a Platform token cannot reach tenant routes and vice versa. Run the tenant/site RLS scripts on real PostgreSQL.
2. Use two tenants and two sites within demo-a to prove Manager/Operator assignment, a site Manager denied from file cameras, Viewer denied from the restricted camera, and Billing denied from video. Revoke a grant and immediately retest a prior WHEP token.
3. Run gateway source/decoder faults, route credential expiry, recorder/MinIO outage, policy version update and invoice replay. Preserve timestamps, response request IDs, alerts and measured process RSS.
4. Only after live evidence, add rollup tables, DB query plans and pool budgets, multi-node origin epoch fencing, bounded site video spool, storage inventory reconciliation, TLS/mTLS, secret management, backups and tested restores.
5. Scale source count, live viewers and recording duty cycle separately with repeatable measurements before setting hardware sizing or commercial SLO.

The user journey and executable commands are in [README](README.md). Production gates and pricing assumptions are in [deployment tests](docs/DEPLOYMENT_TEST_PLAN.md), [SLO](docs/SLO.md) and [capacity/pricing](docs/CAPACITY_AND_PRICING.md). The [AI usage log](docs/AI_USAGE.md) records assistance and verification boundaries.
