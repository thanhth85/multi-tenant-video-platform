# Test guide

Run from the repository root. Python 3.12 and the packages in `backend/requirements.txt`. The older script list is in [tests/README.md](../../tests/README.md).

## Without Docker

These scripts do not open Postgres or Keycloak. Each script prints one `PASS` line and exits 0.

```bash
python tests/unit/test_accounts.py
python tests/unit/test_control_plane.py
python tests/unit/test_consoles.py
python tests/unit/test_role_boundaries.py
python tests/unit/test_phase_cde.py
python tests/unit/test_provisioning.py
python tests/unit/test_new_features.py
python tests/unit/test_import_boundaries.py
python tests/unit/test_generated_client.py
python tests/contract/test_api.py
```

`test_accounts.py` checks login wording, the tenant URL builder, and notice colors read from `frontend/src/shared/ui/Notice.tsx` and the classes in `frontend/src/styles.css`.

Build the UI when Node meets the Vite 7 requirement:

```bash
cd frontend
npm ci
npm run build:platform
npm run build:tenant
```

Node 18 on some development machines does not meet the Vite 7 requirement. `npx tsc -b` in `frontend/` still catches TypeScript errors.

## With Compose

Docker Desktop on this machine uses socket `unix:///Users/trinhthanh/.docker/run/docker.sock` when `/var/run/docker.sock` is missing. Start Docker first if the socket does not exist.

```bash
export DOCKER_HOST=unix:///Users/trinhthanh/.docker/run/docker.sock
docker compose --env-file .env -f infra/compose/compose.yaml -p compose up -d --build
```

Wait until `common-bootstrap`, `tenant-bootstrap`, `common-seed`, and `tenant-seed` exit 0.

Database privileges, using each service's own login. Do not use the postgres user to assert GRANT:

```bash
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec platform-api python tests/security/check_platform_db.py
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec tenant-api python tests/security/check_rls.py
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec tenant-provisioner python tests/security/check_provisioner_db.py
```

The backend image copies only those three security scripts. Integration scripts run on the host, with a token from a real sign-in:

- Platform: `POST http://127.0.0.1:8001/api/v1/platform/login` body `{"login","password"}`.
- Tenant: `POST http://127.0.0.1:8002/api/v1/tenant/login`.

Do not print the token or the password. Check the issuer by decoding the payload between the two dots and reading only `iss` and `aud`.

Manual cases TC-LOGIN-01 through TC-MEMBER-03 are in the [test cases](TEST-CASES.md). Open the consoles at `http://127.0.0.1:5174` and `http://127.0.0.1:5173`. Do not use `localhost:8080`.

## When a case fails

If a unit test fails, fix the code or the expectation in the script and rerun that file. If SQL bootstrap fails, read the bootstrap container log, fix the file under `database/`, and run the bootstrap service again. Do not use `docker compose down -v` unless the intent is to delete local data.
