# System architecture

Local deployment map. Environment variables and Compose are in [environments and Docker](../deploy/ENVIRONMENTS_AND_DOCKER.md). The logical diagram is also in the [README](../../README.md).

## Processes and ports on a development machine

| Process | Host port | Database |
| --- | --- | --- |
| Platform Console | 127.0.0.1:5174 | None. Calls the Platform API through the `/api` proxy. |
| Tenant Console | 127.0.0.1:5173 | None. Calls the Tenant API through the `/api` proxy. |
| Platform API | 127.0.0.1:8001 | CommonDB with login `platform_api` |
| Tenant API | 127.0.0.1:8002 | TenantDB with login `tenant_api` |
| Keycloak | 127.0.0.1:8080 | Realm `orbro-platform`. Token issuer is `http://127.0.0.1:8080/realms/orbro-platform`. |
| Dispatcher, provisioner, media API | Compose network only | Each process uses one database. No process opens both. |
| PostgreSQL CommonDB and TenantDB | No host port | Separate volumes and passwords. |
| MediaMTX, MinIO, Redis, Prometheus | Inside Compose | Redis and object storage do not hold account authority. |

`localhost:8080` on this machine can reach Apache listening on IPv6. Consoles and Keycloak use `127.0.0.1`.

## Path of a signed-in request

1. The browser POSTs `/api/v1/platform/login` or `/api/v1/tenant/login`. It does not send the password straight to Keycloak.
2. The API finds the account with a security-definer function (`platform_account_for_login` or `tenant_account_for_login`), because the application role cannot SELECT the table.
3. The API calls the internal token endpoint `http://keycloak:8080`. The issued token still carries issuer `http://127.0.0.1:8080/...` so the browser and the API can verify it.
4. Later requests send `Authorization: Bearer`. The API checks issuer, audience, and expiry. `platform_role()` and tenant membership both require `status = 1`.

## Video path

A camera or sample file enters the FFmpeg gateway and then MediaMTX. The Tenant Console browser plays it with WHEP/WebRTC. The recorder writes segments to MinIO and metadata to TenantDB. The Platform Console has no video path.

## Account data

| Item | Where it is stored |
| --- | --- |
| Platform manager, operator, status, email | `platform_users` on CommonDB |
| Networks allowed to change a platform manager | `platform_ip_allowlist` |
| Tenant Console address | `platform_settings.tenant_console_base` |
| Platform-side tenant manager profile | `tenant_manager_profiles` |
| Tenant membership, including a manager after provision | `tenant_memberships` on TenantDB |
| Password and `console` attribute | Keycloak |

Local bootstrap and seed live in `database/commondb`, `database/tenantdb`, and `database/seeds/dev`. Re-running the schema does not delete volumes. Compose commands must include project `compose` and the repo `--env-file`.
