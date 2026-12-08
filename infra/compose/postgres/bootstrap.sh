#!/bin/sh
set -eu
: "${PG_ADMIN_PASSWORD:?set PG_ADMIN_PASSWORD}"
: "${DB_PLATFORM_PASSWORD:?set DB_PLATFORM_PASSWORD}"
: "${DB_TENANT_PASSWORD:?set DB_TENANT_PASSWORD}"
: "${DB_MEDIA_PASSWORD:?set DB_MEDIA_PASSWORD}"
: "${DB_WORKER_PASSWORD:?set DB_WORKER_PASSWORD}"
export PGPASSWORD="$PG_ADMIN_PASSWORD"
export PGCONNECT_TIMEOUT=10
# pg_isready only confirms that PostgreSQL accepts connections. It does not
# validate the password in .env against an already initialized data volume.
if ! psql -X -w -h postgres -U postgres -d orbro -v ON_ERROR_STOP=1 -Atqc 'SELECT 1' >/dev/null; then
  echo >&2 'db-bootstrap could not connect as postgres to database orbro.'
  echo >&2 'Check postgres/db-bootstrap logs. If a PostgreSQL volume already exists, reuse its original .env; POSTGRES_PASSWORD does not reset an existing database password.'
  echo >&2 'Keep the volume: do not use docker compose down -v to troubleshoot credentials.'
  exit 2
fi
echo 'db-bootstrap: PostgreSQL connection and admin credentials verified.'
psql -X -w -1 -h postgres -U postgres -d orbro -v ON_ERROR_STOP=1 -v platform_password="$DB_PLATFORM_PASSWORD" -v tenant_password="$DB_TENANT_PASSWORD" -v media_password="$DB_MEDIA_PASSWORD" -v worker_password="$DB_WORKER_PASSWORD" -f /sql/roles.sql
psql -X -w -1 -h postgres -U postgres -d orbro -v ON_ERROR_STOP=1 -f /sql/schema.sql
psql -X -w -1 -h postgres -U postgres -d orbro -v ON_ERROR_STOP=1 -f /sql/platform.sql
