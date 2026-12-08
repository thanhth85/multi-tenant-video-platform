#!/bin/sh
# Operator-run staging backup. Requires pg_dump and mc; credentials come from the environment.
set -eu
: "${BACKUP_DATABASE_URL:?}"
: "${BACKUP_BUCKET_ALIAS:?}"
: "${BACKUP_DIR:?}"
umask 077
mkdir -p "$BACKUP_DIR"
name="platform-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --dbname="$BACKUP_DATABASE_URL" --format=custom --file="$BACKUP_DIR/$name"
sha256sum "$BACKUP_DIR/$name" > "$BACKUP_DIR/$name.sha256"
mc cp "$BACKUP_DIR/$name" "$BACKUP_BUCKET_ALIAS/$name"
mc cp "$BACKUP_DIR/$name.sha256" "$BACKUP_BUCKET_ALIAS/$name.sha256"
# Configure independent object-store versioning, encryption and lifecycle outside this script.
