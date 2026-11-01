#!/bin/sh
# Runs inside the `backup` container.
#  - database dump every night at 02:00 (and once at start-up if today's is missing), kept KEEP_DAYS days
#  - photos/signatures archive every Sunday, kept KEEP_MEDIA_WEEKS weeks
# Files land in deploy/backups/ on the server. COPY THEM OFF THE SERVER too (see DEPLOY.md).
set -u
mkdir -p /backups/db /backups/media

dump_db() {
  f="/backups/db/fibre-$(date +%Y-%m-%d_%H%M).dump"
  if pg_dump -Fc -f "$f.part" && [ -s "$f.part" ]; then
    mv "$f.part" "$f"
    echo "$(date '+%F %T') database backup OK: $f ($(du -h "$f" | cut -f1))" | tee -a /backups/backup.log
    date +%F > /backups/.last_db
  else
    rm -f "$f.part"
    echo "$(date '+%F %T') DATABASE BACKUP FAILED" | tee -a /backups/backup.log
  fi
  find /backups/db -name '*.dump' -mtime +"${KEEP_DAYS:-14}" -delete
}

archive_media() {
  f="/backups/media/media-$(date +%Y-%m-%d).tgz"
  if tar czf "$f.part" -C /media . 2>/dev/null; then
    mv "$f.part" "$f"
    echo "$(date '+%F %T') photo archive OK: $f ($(du -h "$f" | cut -f1))" | tee -a /backups/backup.log
    date +%F > /backups/.last_media
  else
    rm -f "$f.part"
    echo "$(date '+%F %T') PHOTO ARCHIVE FAILED" | tee -a /backups/backup.log
  fi
  find /backups/media -name '*.tgz' -mtime +"$(( ${KEEP_MEDIA_WEEKS:-8} * 7 ))" -delete
}

echo "Backup service started (database nightly 02:00, photos Sundays)"
while true; do
  today=$(date +%F)
  hour=$(date +%H)
  last_db=$(cat /backups/.last_db 2>/dev/null || echo none)
  last_media=$(cat /backups/.last_media 2>/dev/null || echo none)
  if [ "$last_db" = none ] || { [ "$hour" -ge 2 ] && [ "$last_db" != "$today" ]; }; then
    dump_db
  fi
  if [ "$last_media" = none ] || { [ "$(date +%u)" = 7 ] && [ "$hour" -ge 3 ] && [ "$last_media" != "$today" ]; }; then
    archive_media
  fi
  sleep 600
done
