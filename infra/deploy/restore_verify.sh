#!/bin/sh
# Restore into an isolated empty DB, never a live tenant database.
set -eu
: "${RESTORE_DATABASE_URL:?}"
: "${BACKUP_FILE:?}"
: "${BACKUP_SHA_FILE:?}"
sha256sum -c "$BACKUP_SHA_FILE"
pg_restore --dbname="$RESTORE_DATABASE_URL" --no-owner --no-acl "$BACKUP_FILE"
psql "$RESTORE_DATABASE_URL" -v ON_ERROR_STOP=1 -c \
  'SELECT (SELECT count(*) FROM tenants) AS tenants, (SELECT count(*) FROM cameras) AS cameras, (SELECT count(*) FROM recordings) AS recordings;'
