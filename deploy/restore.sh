#!/bin/sh
# Restore the database from a backup file. Run on the server from the deploy/ folder:
#   ./restore.sh backups/db/fibre-2026-11-20_0200.dump
# Photos: tar xzf backups/media/media-YYYY-MM-DD.tgz into the media volume (see DEPLOY.md).
set -eu
FILE="${1:?Usage: ./restore.sh backups/db/<file>.dump}"
[ -s "$FILE" ] || { echo "No such backup file: $FILE"; exit 1; }
DC="docker compose -f docker-compose.prod.yml"

echo "This REPLACES the live database with $FILE."
printf "Type RESTORE to continue: "; read -r ok
[ "$ok" = "RESTORE" ] || { echo "Cancelled."; exit 1; }

$DC stop api scheduler web
$DC exec -T db sh -c 'pg_restore -U fibre -d fibre --clean --if-exists --no-owner' < "$FILE"
$DC up -d
echo "Restored. Check https://$(grep '^DOMAIN=' .env | cut -d= -f2)/api/health/"
