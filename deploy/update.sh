#!/bin/sh
# Install a new version. Run on the server from the deploy/ folder after copying/pulling the new code.
# Takes a database backup first; migrations run automatically when the api container starts.
set -eu
DC="docker compose -f docker-compose.prod.yml"
STAMP=$(date +%Y-%m-%d_%H%M)
mkdir -p backups/db
echo "1/3 Backing up the database (backups/db/before-update-$STAMP.dump)…"
$DC exec -T db pg_dump -U fibre -d fibre -Fc > "backups/db/before-update-$STAMP.dump"
echo "2/3 Building and restarting…"
$DC up -d --build
echo "3/3 Waiting for the app to come back…"
DOMAIN=$(grep '^DOMAIN=' .env | cut -d= -f2)
for i in $(seq 1 30); do
  if curl -fsS "https://$DOMAIN/api/health/" >/dev/null 2>&1; then echo "Update finished — the app is up."; exit 0; fi
  sleep 5
done
echo "The app did not answer within 2.5 minutes. Look at: $DC logs --tail 100 api"
exit 1
