# Multi-node staging deployment model

This folder contains an example namespace and a **partial** default-deny NetworkPolicy. It is intentionally not a production-ready manifest set. Applying it alone blocks the application. Before rollout, choose a CNI that enforces NetworkPolicy and explicitly allow each needed flow after testing: browser/ingress→API/WHEP, gateway→media, media→auth callback, Platform API→CommonDB/OIDC; Tenant API→TenantDB/OIDC/Redis/object store; private dispatcher→provisioner; media API→TenantDB, recorder→TenantDB/object store, and DNS. Test denials from a second tenant and a pod without the intended service label.

| Failure domain | Staging workload | Ownership |
| --- | --- | --- |
| Site 1/2 | Independent gateway with site identity, private RTSP sources, local disk and WAN fault switch | One gateway may restart without changing another site's camera assignment |
| Zone A/B/C | Media origin plus sidecar recorder and persistent spool per origin; expose each origin through its own WHEP DNS/ICE endpoint | A camera is written only to its assigned origin; route points to the current lease |
| Control | 2+ backend replicas; one controller leader; separate HA CommonDB and TenantDB PostgreSQL, Redis, Keycloak and S3-compatible storage | Both PostgreSQL databases are authoritative for their own data; Redis may be lost without losing manifests/ledger |

The Compose controller has a single-origin lease algorithm. Its epoch is stored but **not fenced at publishers and recorder**. Do not claim seamless failover or deploy two active origins for the same path until placement acknowledgements, epoch validation, source switching and double-writer tests are implemented. A second MediaMTX pod without relay routing would break playback.

Secrets are injected by a cluster secret manager, never committed to Kubernetes manifests: separate runtime and worker DB accounts, gateway identity per site, OIDC configuration, object-store credentials and route-signing key. TLS/mTLS termination, public TURN/ICE and camera source credential vault need environment-specific configuration. The backend/recorder Docker images are reference builds; tag them by immutable digest after CI scanning.

Run the [deployment test plan](../../../docs/DEPLOYMENT_TEST_PLAN.md) first. `../backup.sh` exports two PostgreSQL metadata databases with SHA-256 to an independently protected bucket; `../restore_verify.sh` restores to **two empty isolated databases**. These scripts do not provide PITR or back up object bytes. Add WAL archiving, object replication/versioning, restore of actual video bytes and a measured RPO/RTO before production.
