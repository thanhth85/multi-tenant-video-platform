# Deployment and acceptance gates — A–E

The single-host Compose integration environment cannot prove multi-node failure, regional recovery or 500,000 camera throughput. `infra/deploy/staging/` contains an example network boundary and a concrete topology/testing model, not a production manifest.

| Gate | Action | Evidence required |
| --- | --- | --- |
| A tenant security | Two OIDC identities, cross-tenant camera/site/manifest/object/invoice/WHEP requests; secret rotation and RLS using runtime role | Every foreign request denied, no URL credential/secret in API response or logs; auth callback rejects revoked/deleted path |
| B policy and billing | Change 7/30/90/365-day plan policy, event/continuous mode, duplicate and late meter events, close/replay invoice | Versioned policy selected by event time, manifest/usage balance reconciled, closed amount stable with defined cutoff |
| C site and storage | 15-s source loss, gateway restart, WAN outage, MinIO outage, recorder kill, disk fill, event arrives late, legal hold | State transitions, bounded spool, no silent missing segment, duplicate-free manifest and restored object/ledger |
| D multi-node | Two origins with distinct public WHEP/ICE addresses, one read replica, node kill and controller failover | Assignment epoch fenced at gateway/recorder, no double writer, route switches after acknowledgement; capture gap and recovery |
| E fleet/DR | Distributed camera and viewer generators; 100→1,000→5,000/tenant, 100 tenants then 100k/500k, multi-day soak, isolated DB+object restore | Codec/bitrate/duty/viewer mix, CPU/RSS/NIC/GPU, PUT/GET rate, browser decode/latency, cost, RPO/RTO and SLO raw time series |

Current automated checks: offline unit/contract, Python syntax, SQL parse, Compose YAML and React build; live RLS/cross-tenant, 15-s chaos and API load scripts are supplied but need a Docker host. Source-count and browser viewer-count are different axes. The API load harness measures request latency only. Add recording inventory repair, completed-segment notification, long-outage site video spool, publisher/recorder epoch fencing, cross-region object durability and real load generators before a production gate can pass.

Staging topology: two site gateways with independent WAN fault switches; at least three compute failure domains; two media origins with node-specific public WHEP/TURN and recorder/spool ownership; independent CommonDB/TenantDB HA with WAL/PITR and paired isolated restore; private Redis/Keycloak/object store; Prometheus and alert routing. Apply deny-by-default network policies with a CNI that enforces them and exercise both positive and negative paths. Store workload secrets externally and pin image digests. `backup.sh`/`restore_verify.sh` are a starting point for DB metadata only. Include object bytes and video playback in restore evidence.

## Two-database acceptance gate

Create a tenant while the provisioner is unavailable. Check CommonDB `platform_operations` remains provisioning/failed with a pending outbox event, no active TenantDB membership is returned, and the Platform UI displays pending. Restore the provisioner and verify only one inbox application, active site/Manager access, and a fresh `tenant_report_rollups.measured_at`. Repeat after killing the dispatcher between TenantDB commit and CommonDB acknowledgement. Compare canonical IDs/versions against projections after backup/restore; no cross-database FK or implicit rollback exists.
