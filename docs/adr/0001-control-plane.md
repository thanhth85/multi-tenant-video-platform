# ADR 0001 — Control/media/storage separation

Status: accepted for the v0.3 reference implementation, 7 December 2026.

FastAPI handles OIDC identity, tenant membership/RLS, camera/policy/quota, media authorization, manifests, audit and billing. MediaMTX handles RTSP/WHEP and native fMP4 segment writing; FFmpeg gateway workers pull site RTSP and publish. Separate controller, recorder and operations workers reconcile leases, objects/usage and advisory alerts. PostgreSQL is authoritative and Redis is ephemeral. The browser sends OIDC requests for routes and receives time-bounded media grants; live video bypasses FastAPI.

The single-host Compose origin, per-camera FFmpeg processes, shared recording volume and site-local JSON secrets are pilot choices. Multi-node publish fencing, durable video spool, TLS/workload identity, object inventory reconciliation and measured scale are required before production. Fresh bootstrap SQL is not an upgrade/rollback system.
