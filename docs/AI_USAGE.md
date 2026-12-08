# AI usage log and retrospective — Multi-Tenant Video Surveillance Platform v0.3

| Field | Record |
| --- | --- |
| Tool | ChatGPT Work / Codex, interactive architecture, code changes, test design and documentation |
| Model | GPT-6 family for this working session; the exact deployment build is not exposed. Earlier conversations may have used different models, so they are not assigned a fabricated build. |
| Product version/date | v0.3 dual-console reference implementation, 7 December 2026. Product version is not the model version. |
| Independent checks | Python unit/contract (including console role/DTO checks) and compile, pglast SQL parser, PyYAML Compose inspection, separate Platform/Tenant React TypeScript/Vite builds. Live Docker, Keycloak and PostgreSQL integration were unavailable here. |

These are summaries of actual conversation themes and implementation work, not fabricated verbatim transcripts. Candidate-supplied Windows video/log observations and assistant-run offline tests are different evidence.

| # | Request and purpose | AI contribution | Human verification / correction |
| --- | --- | --- | --- |
| 1 | Build a camera registry, four-tile web monitoring and local RTSP loop. | Split FFmpeg source, MediaMTX transport, Python control and browser preview. | Candidate installed MediaMTX/FFmpeg on Windows and supplied publisher/RTSP screenshots and logs. |
| 2 | Diagnose black tiles and “No decoded frame within watchdog interval.” | Suggested separate source, RTSP packet, decoder and viewer checks. | Candidate showed FFprobe/FFmpeg frames absent on some paths despite established RTSP connections; “connected” was not accepted as video evidence. |
| 3 | Check 4→32 channels, FPS changes, resource telemetry and reconnect behavior. | Proposed copy-mode fixture when H.264 compatible, channel-level restart, health events and chaos/hot-config scenarios. | Candidate ran local Windows demo and shared observed FPS/status; no universal throughput or memory-leak claim followed from screenshots. |
| 4 | Design 100 tenants with 1,000–5,000 cameras/tenant, chosen recording policy and hybrid sites. | Proposed gateway, control plane, media controller, recorder, object manifests, quota and A–E gates. | Candidate chose site gateway/central storage and requested pricing/capacity assumptions; high-scale arithmetic remains unbenchmarked. |
| 5 | Build secure tenant foundation and policy/quota with React/PostgreSQL. | Drafted OIDC/RLS, scoped media access, versioned policy, ledger replay and local fixture. | Offline JWT/media and plan checks passed; live PostgreSQL RLS and browser WHEP still require Docker execution. |
| 6 | Deliver an A–E reference implementation rather than only a roadmap. | Added site connector, private source fixture, recorder/MinIO/manifest, lease route, feature-based React, alerts, monitoring, tests and staging templates. | Ran Python unit/contract, compile, SQL parser, Compose YAML and TypeScript build. Docker was unavailable; storage correctness, node failure and performance remain open tests. |
| 7 | Make the dashboard understandable by role and show tenant registration, plan and online cameras. | Built Platform/Tenant Console navigation, source heartbeat aggregate, plan price redaction and a live role-check script. | Offline console arithmetic/auth tests and React build passed. Browser layout, Keycloak role login, PostgreSQL function privileges and source-health accuracy must be checked on the supplied Compose stack; no screenshot claim is made. |
| 8 | Separate Platform and Tenant services, assign Operators to tenant IDs and Managers to sites; document the flows and shared API contract. | Split three FastAPI entrypoints and two Vite console bundles, separate OIDC audiences/DB roles, guarded platform functions, site-grant RLS, strict request models and request-ID error responses; rewrote README/REPORT and added role/DB probes. | Reran offline contract/unit scripts, Python compile, SQL parser, Compose YAML parser and two TypeScript builds. Identified and corrected overly broad SQL exception handling and tenant-wide usage with camera-less events. A real PostgreSQL bootstrap, live role revocation, Keycloak SSO and WebRTC remain target-host tests. |

## AI retrospective (about 380 words)

AI helped most with decomposition and consistency across control, media and storage. The camera API alone cannot receive frames from a private site; separating the site agent from MediaMTX and keeping video bytes off FastAPI made the data path easier to explain and test. AI also accelerated repetitive work: SQL schema and RLS policies, API models, React feature extraction, token scope checks, deterministic storage keys, usage arithmetic and test harnesses. I used it to turn high-level phases into specific contracts: an authorized camera route, a gateway config revision, a completed segment manifest and a tenant-scoped recording response.

I still had to verify the meaning and practical limits of each result. An RTSP session can exist with no decoded video; earlier Windows traces showed exactly this. A browser tile that says “connected” is therefore insufficient: source progress, origin availability and a decoded browser frame need separate checks. I also had to distinguish code paths from operational proof. Python tests can validate a route grant's scope and a record parser, but they cannot prove a PostgreSQL RLS policy is enforced by the runtime role or that WebRTC ICE works through a real network. The React build validates types and bundling, not playback. I documented the Docker commands and cross-tenant/chaos tests so these claims can be verified on a suitable host.

The assistant can oversimplify storage and billing. A hash calculated before upload is not a periodic object inventory; a successful object PUT followed by a database crash can leave an orphan. An invoice snapshot can be reproducible for the same ledger yet wrong if late events or effective-dated plan changes are ignored. The current recorder retries deterministic keys and charges committed segments once, but still needs reconciliation, billing watermark, tax and proration rules. Event recording also discards segments before late detections arrive. In the dual-console change, I checked SQL error mappings and found that a broad exception handler hid privilege failures as 409, and a camera-less usage event was invisible even to a fully scoped Billing account; both needed correction. These are explicit limits, not silently treated as complete product behavior.

Finally, a three-node diagram and a capacity formula do not establish a 500,000-camera service. FFmpeg processes, codecs, simultaneous viewers, object request rates, WAN outages and restore operations all change the first bottleneck. Before proposing service levels or commercial prices I would run distributed source and viewer generators, collect CPU/RSS/NIC/object metrics, replay failure logs, restore the database and video inventory, and compare measured cost per camera against assumptions. Any production promotion requires an engineer to explain, modify and rerun the critical paths without depending on AI output as evidence.

## Primary technical references

- MediaMTX recording and segment variables: https://mediamtx.org/docs/features/record
- MediaMTX scalability: https://mediamtx.org/docs/features/scalability
- PostgreSQL row-level security: https://www.postgresql.org/docs/17/ddl-rowsecurity.html
- Redis Pub/Sub semantics: https://redis.io/docs/latest/develop/pubsub/
- Kubernetes NetworkPolicy: https://kubernetes.io/docs/concepts/services-networking/network-policies/
