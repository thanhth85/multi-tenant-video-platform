#!/bin/sh
# Two separate consistent logical backups; object bytes need their own snapshot.
set -eu
: "${BACKUP_COMMON_DATABASE_URL:?}"
: "${BACKUP_TENANT_DATABASE_URL:?}"
: "${BACKUP_BUCKET_ALIAS:?}"
: "${BACKUP_DIR:?}"
umask 077
mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
for kind in common tenant; do
  if [ "$kind" = common ]; then url="$BACKUP_COMMON_DATABASE_URL"; else url="$BACKUP_TENANT_DATABASE_URL"; fi
  file="$BACKUP_DIR/$kind-$stamp.dump"
  pg_dump --dbname="$url" --format=custom --file="$file"
  sha256sum "$file" > "$file.sha256"
  mc cp "$file" "$BACKUP_BUCKET_ALIAS/$(basename "$file")"
  mc cp "$file.sha256" "$BACKUP_BUCKET_ALIAS/$(basename "$file.sha256")"
done
# These dumps are not atomic across DBs. Replay outbox/inbox and reconcile manifests after restore.
