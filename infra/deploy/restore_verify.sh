#!/bin/sh
# Restore the two dumps into isolated empty databases, never live volumes.
set -eu
: "${RESTORE_COMMON_DATABASE_URL:?}"
: "${RESTORE_TENANT_DATABASE_URL:?}"
: "${COMMON_BACKUP_FILE:?}"
: "${TENANT_BACKUP_FILE:?}"
sha256sum -c "$COMMON_BACKUP_FILE.sha256"
sha256sum -c "$TENANT_BACKUP_FILE.sha256"
pg_restore --dbname="$RESTORE_COMMON_DATABASE_URL" --no-owner --no-acl "$COMMON_BACKUP_FILE"
pg_restore --dbname="$RESTORE_TENANT_DATABASE_URL" --no-owner --no-acl "$TENANT_BACKUP_FILE"
psql "$RESTORE_COMMON_DATABASE_URL" -v ON_ERROR_STOP=1 -c \
  'SELECT (SELECT count(*) FROM tenants) AS tenants, (SELECT count(*) FROM platform_outbox WHERE delivered_at IS NULL) AS pending;'
psql "$RESTORE_TENANT_DATABASE_URL" -v ON_ERROR_STOP=1 -c \
  'SELECT (SELECT count(*) FROM tenants) AS projections, (SELECT count(*) FROM cameras) AS cameras, (SELECT count(*) FROM recordings) AS recordings;'
# Next: compare IDs/versions, replay pending outbox, inspect object-store checksums.
