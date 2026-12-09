# Environments and Docker

Environments are `dev`, `qa`, `stage`, and `product`.

| Environment | Non-secret config | Secrets |
| --- | --- | --- |
| dev, qa | `deploy/config/dev/api.env`, `deploy/config/qa/api.env` | repo-root `.env` created by `infra/compose/create_env.py` for local Compose |
| stage | `deploy/config/stage/api.env` | `/etc/mtvp/stage.env`, selected with `MTVP_ENV_FILE` |
| product | `deploy/config/product/api.env` | `/etc/mtvp/product.env`, selected with `MTVP_ENV_FILE` |

`MTVP_ENV_FILE` fills only variables that are not already set. Stage and product refuse to start when a required variable is missing, when `OIDC_ISSUER` points at localhost, when the audience does not match the process (`platform-api` or `tenant-api`), or when the tenant API has `OBJECT_SECURE` unset. The checked names are in `backend/shared/config/settings.py`.

Compose for local integration is `infra/compose/compose.yaml`. It runs two Postgres services, `common-outbox`, `report-projection`, `tenant-provisioner`, `quota_alerts`, and `reconciliation`. SQL is mounted from `database/`. Do not publish the database ports or the private provisioner.

`deploy/secrets/secrets.example.env` lists secret names. The real server file stays out of git.
