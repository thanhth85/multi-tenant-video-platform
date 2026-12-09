# Two-database cutover: data-preserving plan

The v0.4 Compose file creates `common_pgdata` and `tenant_pgdata`. It does **not** read, modify or delete the old `platform_pgdata` volume. Never use `docker compose down -v` on a stack containing user data.

1. Freeze writes on v0.3, record a timestamp and take a verified `pg_dump -Fc` plus MinIO/recording-spool backup. Preserve original `.env`, object keys and media credentials. Restore the dump to an isolated staging PostgreSQL 17.6 instance.
2. Populate an **empty** CommonDB with `plans`, `tenants`, `sites`, `platform_users`, assignments and audit history. Populate an **empty** TenantDB with identical tenant/site/plan IDs as projections, memberships/grants, cameras/health/events, policies, usage/recordings/invoices/alerts/audit and placement. Mark copied projections `active`, set source versions, map old role codes deliberately, and import historical ledger/recording sequences with their IDs. Use a one-off reviewed migration script; none is shipped in this prototype.
3. Assert per-table counts/checksums, foreign keys, unique paths, ledger replay, object SHA-256, RLS for two tenants and sites, first Manager access, invoice totals, and that Platform login has no media SELECT. Verify pending operations are empty or replayed via outbox/inbox. Run report rollup once, check `measured_at`.
4. Switch API DSNs and clients during a planned outage, observe reporter/recorder/media callbacks, then unfreeze writes. Keep original volume/backup read-only for rollback. A rollback after new writes requires a reconciliation plan; blindly restarting v0.3 loses new tenant/recording data.

`infra/deploy/backup.sh` and `restore_verify.sh` are two-database staging examples. The pair of logical dumps is **not atomic across databases**. Capture change-log/outbox positions and reconcile after restore. Add PITR, object replication, legal-hold and retention checks before production.
