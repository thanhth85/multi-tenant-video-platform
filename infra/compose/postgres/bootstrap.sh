#!/bin/sh
set -eu
: "${DB_HOST:?set DB_HOST}"
: "${DB_NAME:?set DB_NAME}"
: "${PG_ADMIN_PASSWORD:?set PG_ADMIN_PASSWORD}"
: "${SQL_DIR:?set SQL_DIR}"
export PGPASSWORD="$PG_ADMIN_PASSWORD" PGCONNECT_TIMEOUT=10
if ! psql -X -w -h "$DB_HOST" -U postgres -d "$DB_NAME" -v ON_ERROR_STOP=1 -Atqc 'SELECT 1' >/dev/null; then
  echo >&2 "Cannot authenticate to $DB_HOST/$DB_NAME; check its volume password and .env. Never use down -v to fix credentials."
  exit 2
fi
psql -X -w -1 -h "$DB_HOST" -U postgres -d "$DB_NAME" -v ON_ERROR_STOP=1 \
  -v platform_password="${DB_PLATFORM_PASSWORD:-}" -v dispatcher_password="${DB_DISPATCHER_PASSWORD:-}" \
  -v tenant_password="${DB_TENANT_PASSWORD:-}" -v media_password="${DB_MEDIA_PASSWORD:-}" \
  -v worker_password="${DB_WORKER_PASSWORD:-}" -v provisioner_password="${DB_PROVISIONER_PASSWORD:-}" \
  -f "$SQL_DIR/roles.sql"
psql -X -w -1 -h "$DB_HOST" -U postgres -d "$DB_NAME" -v ON_ERROR_STOP=1 -f "$SQL_DIR/schema.sql"
if [ "$DB_NAME" = common ]; then
  psql -X -w -1 -h "$DB_HOST" -U postgres -d "$DB_NAME" -v ON_ERROR_STOP=1 -f "$SQL_DIR/functions.sql"
fi
