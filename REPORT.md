# Technical report — Multi-Tenant Video Surveillance Platform v0.4

**Review date:** 8 December 2026. **Scope:** two-database CommonDB/TenantDB integration reference, two separate consoles/APIs, private provisioner, MediaMTX/FFmpeg path and existing recording/policy/quota pilot. Docker, live PostgreSQL and browser playback were unavailable in this workspace; no live success or resource measurement is claimed.

## 1. System structure and media path

```mermaid
flowchart TB
  Site["RTSP site camera"] --> GW["Gateway FFmpeg"]
  Files["Local demo files"] --> PUB["FFmpeg publishers"]
  GW --> MT["MediaMTX origin"]
  PUB --> MT
  MT -->|"WHEP / WebRTC"| Viewer["Tenant browser"]
  MT -->|"fMP4 segments"| REC["Recorder"]
  REC --> OBJ["MinIO objects"]
  REC --> TD["TenantDB metadata"]
```

Gateway FFmpeg copies a compatible H.264 source. Changing FPS/resolution starts a camera-specific FFmpeg `fps/scale + libx264` variant, which decodes and re-encodes that channel. A site gateway is bounded to 16 channels in this Compose fixture; four separate file publishers are reproducible inputs. MediaMTX handles RTSP publish and WebRTC playback. Python handles OIDC, authorization, metadata, control and recording manifests; it does not decode all 32 streams into MJPEG. The recorder hashes and uploads completed segments, then commits a manifest and usage ledger. Live tiles clean up peers and tracks when hidden/unmounted; playback is a separate authorized segment path.

### Control and data authority

```mermaid
flowchart TB
  PA["Platform API"] --> C["CommonDB canonical tenants/sites"]
  C --> O["Durable outbox"]
  O --> D["Dispatcher"]
  D --> P["Private Tenant provisioner"]
  P --> I["TenantDB inbox + projections"]
  TA["Tenant API + Media API"] --> I
  I --> R["Timestamped report rollup"]
  R --> D
```

CommonDB owns Platform Manager/Operator role codes, tenant assignments, canonical tenant/site IDs and plan version, operations, audit and report rollups. TenantDB owns a projection of tenant/site/plan identity and all Tenant Manager/Operator/Viewer/Billing grants, camera/media, recording, policy, usage, alert and invoice tables. They are **two PostgreSQL instances** with independent credentials and volumes; no cross-DB FK/SQL join/transaction exists. A Platform creation transaction stages canonical rows and outbox work; the private provisioner applies a typed, idempotent event to the TenantDB inbox. It acknowledges provisioning, then receives a separate activation event. Platform reports use rollups with a freshness timestamp. Platform API has no media tables; Tenant API cannot select Platform role tables. Provisioner has EXECUTE-only function grants, not direct table write. See [README database/API map](README.md#database-ownership-and-permissions).

## 2. Core design decisions

| Subject | Implemented choice | Known limit |
| --- | --- | --- |
| Concurrency | Independent API processes, per-site gateway/FFmpeg camera workers, separate media/controller/recorder/operations jobs | The single-host Compose topology is not 100-tenant capacity proof |
| Per-tile FPS | Configuration revision triggers only one gateway channel restart; default copy path, changed FPS/size transcodes | Verify source codec/WebRTC compatibility, CPU and unaffected channel uptime on real sources |
| State and fault handling | FFmpeg progress/watchdog and bounded backoff; camera health states/events; browser tile retry | RTSP connection or publisher process alone does not prove decoded browser frames |
| Tenant provisioning | CommonDB outbox → private HTTP → TenantDB inbox; fail-closed projection while pending; operation ID and retry details | No atomic two-DB commit; worker health/lag and poison events require alerting and operator repair |
| Auth | Distinct OIDC audiences, SQL-guarded Platform functions, TenantDB subject/site RLS, short WHEP route and MediaMTX recheck | A real Keycloak account must already exist; no identity provisioning/payment provider yet |
| Plans and quota | Versioned plan snapshot, policy simulator, storage ledger, deterministic invoice preview and soft alerts | No hard storage reservation, late-event watermark, taxes, proration or actual payment settlement |
| Reporting | Timestamped CommonDB rollups from TenantDB, assignment-filtered Platform read | Poll scans active cameras; large fleets need incremental/event-driven counters and freshness SLO |
| Recovery | Two-DB backup/restore examples and replayable outbox/inbox | No automated old-data migration, dual-DB PITR or object-store/manifest reconciliation drill |

`tenant_apply_provision` rejects duplicate event IDs and conflicting tenant/site/plan identities. `platform_outbox` leases a pending event, retries HTTP with capped backoff, and retains an operation error after repeated failure. If an acknowledgement is lost after TenantDB commits, the same event ID returns as already applied, then CommonDB advances. Tenant requests require an `active` local projection. The UI polls the operation and labels stale report telemetry. One-way report rollups do not grant the Platform API camera table access.

## 3. Tests and measured outcomes

| Evidence | Result here | Live acceptance gate |
| --- | --- | --- |
| Python unit/contract scripts for OIDC, camera scope, role delegation, console routing and private provisioning envelope | PASS after changes | Rerun with pinned image/Python version |
| Python compile, SQL parser, YAML parser | PASS (syntax/graph only) | Bootstrap both fresh PostgreSQL instances and inspect SQL grants |
| React/TypeScript/Vite builds | Platform and Tenant PASS separately | Browser login, 4/16 visible WebRTC peers, unmount/reconnect and stale report UI |
| TenantDB RLS, PlatformDB privilege, provisioner function-only role | Scripted, **not run live here** | Run three DB privilege scripts inside their containers |
| Outbox replay, cross-DB failure window, initial Manager access | Scripted, **not run live here** | Create a tenant via 202 API, interrupt/restart dispatcher, poll active; check no early access |
| Concurrent streams/FPS, glass-to-glass latency, CPU/GPU/RSS/network, storage PUT rate | **No new numerical measurement** | Run 4/16/32 sources and viewers, record per-channel FPS/latency and process metrics |
| Existing-volume cutover and object restore | **Not executed** | Rehearse [data-preserving cutover](docs/MIGRATION_TWO_DATABASES.md) on backups |

A past screenshot or `connected` status is not a measured WebRTC frame latency. For a scale exercise use the camera source, viewer and recording duty cycle as separate load dimensions. At 2 Mbps, 100,000–500,000 cameras continuously transmitting generate 200–1,000 Gbps and 2.16–10.8 PB of video per day **before** replication/egress. Ten-second segments at 500,000 continuously recorded cameras imply ~50,000 objects/s. These are arithmetic estimates, not tested capacity. The likely first bottleneck at 8→80 depends on transcode CPU, MediaMTX NIC/buffers, recorder/object PUTs, then browser decoder limits. At 100,000+ cameras the per-process/per-poll model and full-scan rollups need sharding, aggregation and an explicit capacity budget.

## 4. Operations and rollout sequence

1. Start fresh development CommonDB and TenantDB, ensure bootstrap/seed complete, test each runtime role and separate OIDC audiences. Keep prior volumes intact; no implicit migration.
2. Create an assigned Platform Operator, tenant and first site Manager. Verify `202 → provisioning → active`, retry same inbox event and withhold Tenant access while pending. Stop the provisioner for 15 seconds and check outbox attempt/error, then restart.
3. Test two tenants and multiple sites: site Manager sees only assigned video, Viewer cannot write, Billing cannot view video; revoke a site grant and retest an already issued WHEP route.
4. Inject source drop, decoder stall, MediaMTX/network fault, MinIO/DB outage and one-camera FPS change. Collect event history, worker logs, retry counter, PID/uptime, browser decoded frames, object checksum and ledger replay.
5. Rehearse independent DB backups/restores, report rollup reconciliation, object inventory and pending outbox replay. Add PITR, isolation policy, secret rotation and evidence for SLO. Then measure source/viewer/recording scale separately before production claims.

The [README](README.md) contains exact launch and test commands. [Backend ownership](docs/BACKEND_DATA_ARCHITECTURE.md), [React layout](docs/FRONTEND_ARCHITECTURE.md), [deployment tests](docs/DEPLOYMENT_TEST_PLAN.md), [capacity/pricing](docs/CAPACITY_AND_PRICING.md) and [AI usage](docs/AI_USAGE.md) provide additional detail.
