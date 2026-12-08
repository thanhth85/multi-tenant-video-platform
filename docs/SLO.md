# Multi-Tenant Video Surveillance Platform v0.3 — proposed objectives

| Signal | Initial target to validate | Source needed |
| --- | --- | --- |
| Camera ingest availability | 99.9% monthly per tenant, excluding declared site outage | Gateway packet/frame heartbeat and media path state |
| First playable frame after open | p95 < 3 s on supported network/client | Browser ICE/WHEP and decoded-frame timestamps |
| Recorded segment durability | 99.999% acknowledged segment availability | Recorder manifest, checksums and object-store audit |
| Metering reconciliation lag | p99 < 15 min | Recorder events and ledger reconciliation |
| Control API availability | 99.9% monthly | External probe and error-rate metrics |

These are design targets, not test results. Instrument capture-to-display latency separately from packet age. Add per-camera/source failure taxonomy, process RSS/CPU, ingress/egress, spool occupancy, segment upload/retry, PostgreSQL pool saturation and RLS-denial audit. Version 0.2 exposes Prometheus counters/gauges and advisory alerts, but has no Alertmanager or validated fleet SLO. Each objective requires a monitored pilot and an agreed exclusion policy before becoming a service commitment.
