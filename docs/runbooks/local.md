# Local diagnosis

Run Compose commands from repository root with `docker compose --env-file .env -f infra/compose/compose.yaml` as prefix.

1. `ps` should show PostgreSQL, Keycloak, backend, MediaMTX, Redis, MinIO, controller, gateway, recorder, operations, fixtures, Prometheus and frontend; `db-bootstrap`/`demo-seed` exit 0. Inspect `logs --tail=100 db-bootstrap demo-seed backend` if startup fails.
2. `exec backend python tests/security/check_rls.py` checks runtime-role isolation. A route 503 means no active controller lease or Redis is down. 401/403 requires checking OIDC issuer/audience, membership, route scope, path and gateway/publisher credential. Never print credentials in a shared log.
3. `logs --tail=100 source-publisher gateway mediamtx media-controller` distinguishes source, site FFmpeg and origin. `python tests/chaos/interrupt_source.py` stops/restores the private fixture. `GET /api/tenants/{id}/cameras/{id}/events` shows gateway state transitions. Source/RTSP availability is not decoded video.
4. `logs --tail=100 recorder minio operations` and Prometheus `recorder_spool_segments`, `recorder_uploaded_segments_total`, `recorder_errors_total` show upload backlog. Compare tenant recording manifest, MinIO object key/checksum and usage balance before claiming durability. Never delete a held object manually.
5. Browser Developer Tools: inspect route API, WHEP POST/DELETE, CORS, ICE candidate, `playing` event and video decode stats. The tile's retry restarts that peer; page/tenant change should release previous sessions. Reproduce with 1, 4, 9 and 16 tiles and observe process/browser memory.
6. `down` retains named volumes; `down -v` destroys local DB/object/spool data. Back up before resetting. Run restore verification into an isolated empty database, never the live one.

The pilot has no production alert delivery, cross-node failover, bounded video spool or object inventory repair.
