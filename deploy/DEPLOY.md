# Putting Fibre Build Tracker on a server

This guide takes you from an empty server to a running system with HTTPS, scheduled jobs and nightly backups. It takes about an hour, plus waiting for DNS.

Everything runs in Docker on one Linux server: Caddy (HTTPS), Django, PostgreSQL, the scheduler and the backup job. The same setup works on a cloud machine or a server in your own office.

## 1. Get a server

| | Pilot (1–3 regions) | Full programme |
|---|---|---|
| CPU / RAM | 2 vCPU / 4 GB | 4 vCPU / 8 GB |
| Disk | 60 GB SSD | 150 GB SSD (photos grow ~30 GB per 100,000) |
| OS | Ubuntu 24.04 LTS | Ubuntu 24.04 LTS |

**Before you choose where to host, check with ICTA.** Kenya's data protection rules can require government-related data to be processed and stored in Kenya. Hosting options in Kenya include local data centres such as iXAfrica, Africa Data Centres and Safaricom Cloud, or a server in your own office.

**Open these ports to the internet:** 80 and 443. Keep SSH (22) limited to your office IP if you can.

## 2. Point the web address at it

Create a DNS **A record**, for example `fibre.yourcompany.co.ke`, pointing to the server's public IP. Check it from your laptop:

```
ping fibre.yourcompany.co.ke
```

The reply must show the server's IP. Caddy can only get the HTTPS certificate once this works.

## 3. Install Docker (on the server)

```
sudo apt update && sudo apt -y upgrade
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # then log out and back in
sudo apt -y install git ufw
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw --force enable
```

## 4. Copy the code and fill in the settings

```
sudo mkdir -p /srv && sudo chown $USER /srv && cd /srv
git clone <your repository URL> fibre-tracker        # or copy the folder with scp/rsync
cd fibre-tracker/deploy
cp .env.example .env
openssl rand -hex 24      # paste as POSTGRES_PASSWORD   58dafc9463c1e3c422bd759d1e635f9bcbd7536d4304203c
openssl rand -hex 32      # paste as DJANGO_SECRET_KEY   1bda37763cb6410e601a6815ce5894eecc919217fa35c50dc922d3f2877ecdf9
nano .env                 # DOMAIN, ACME_EMAIL, the two secrets, email settings
```

Keep a copy of `.env` somewhere safe, such as a password manager. Without `POSTGRES_PASSWORD` the backups are still readable, but the secret key logs everyone out if it's lost.

## 5. Start it

```
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps          # all should be "running" / "healthy"
curl https://fibre.yourcompany.co.ke/api/health/      # {"status": "ok", "database": "ok", ...}
```

The first build takes 5–10 minutes. Then create the first project manager account:

```
docker compose -f docker-compose.prod.yml exec api python manage.py createsuperuser
```

Open `https://fibre.yourcompany.co.ke` and sign in.

**Do not run `seed_demo` on the live server.** It creates fictional hubs and demo logins.

## 6. Load the real data

In the web app, signed in as the PM:

1. **Settings:**
   - company name, address, KRA PIN, logo,
   - bank details,
   - payment terms,
   - ICTA address and KRA PIN,
   - VAT and retention %,
   - invoice prefix.
2. **Settings → Regions & targets:** rename the placeholder ICTA and KPLC regions to the official lists.
3. **Settings → Contract rate card:** the real BoQ rates.
4. **Settings → SLA targets:** the response and restore times agreed for P1–P4.
5. **Settings → Subcontractors:** add each firm with its skilled, unskilled and staff day rates.
6. **Data imports** (always use **Check only** first):
   1. hubs and design km,
   2. institutions,
   3. material master and costs,
   4. stock issues.

   Download each template from the Data imports page.
7. **Settings → Users:**
   - one account per person, with the right role and an email address so password resets work,
   - a mobile number for anyone who should get SMS,
   - assign a supervisor to each hub (Hubs → edit).

## 7. Point the phone app at the server and build it

In `mobile/src/config.js` set:

```
export const DEFAULT_SERVER = 'https://fibre.yourcompany.co.ke';
```

Then, from the `mobile` folder, build the APK: `npm run build:apk` (see `mobile/README.md`). Share the APK with the pilot crews. They sign in with their own accounts.

## 8. Backups — and copy them off the server

The `backup` container writes to `deploy/backups/` on the server:
- `db/fibre-YYYY-MM-DD_HHMM.dump`: the database, every night at 02:00, kept 14 days,
- `media/media-YYYY-MM-DD.tgz`: photos and signatures, every Sunday, kept 8 weeks,
- `backup.log`: one line per backup. Check it is growing.

**A backup that only lives on the same server is lost with the server.** Copy `deploy/backups/` somewhere else every day: your office NAS, OneDrive/SharePoint, or another cloud bucket. For example, with [rclone](https://rclone.org) configured for your storage, add this crontab line on the server (`crontab -e`):

```
30 3 * * *  rclone sync /srv/fibre-tracker/deploy/backups remote:fibre-backups --log-file /var/log/rclone-fibre.log
```

**Test a restore before go-live, and once a quarter after.** On a spare machine, follow steps 3–5, copy a dump across, and run `./restore.sh backups/db/<file>.dump`. To restore photos:

```
docker run --rm -v fibre-tracker_media:/media -v "$PWD/backups:/b" alpine tar xzf /b/media/media-YYYY-MM-DD.tgz -C /media
```

## 9. Updating to a new version

```
cd /srv/fibre-tracker && git pull          # or copy the new code over
cd deploy && ./update.sh
```

`update.sh` backs up the database first, rebuilds, applies database changes automatically, and waits for the health check. If something goes wrong, `./restore.sh backups/db/before-update-<time>.dump` puts the database back. Then reinstall the previous code.

## 10. Day-to-day checks

- **Is it up?** `https://<domain>/api/health/` returns `"status": "ok"`. Point a free uptime monitor, such as UptimeRobot, at it so someone gets an email if it goes down.
- **Logs:** `docker compose -f docker-compose.prod.yml logs --tail 200 api` (or `scheduler`, `web`, `backup`).
- **Notifications that failed to send:** Django admin → Deliveries, filtered by status "Failed".
- **Disk space:** `df -h` and `du -sh deploy/backups`. Photos and backups are what grow.
- **Security updates:** `sudo apt update && sudo apt -y upgrade` monthly. Reboot if asked; the containers restart by themselves.

## What runs where

| Container | What it does |
|---|---|
| `web` | Caddy: gets and renews the HTTPS certificate, serves the web app, static files and photos, and passes `/api` and `/admin` to Django |
| `api` | Django + gunicorn. Applies database changes on start |
| `scheduler` | `run_scheduler`: notifications every 5 minutes (retries, SMS held overnight, SLA warnings, the 17:00 approvals digest) and preventive-visit generation nightly |
| `db` | PostgreSQL 17, data in the `pgdata` volume |
| `backup` | nightly database dump and weekly photo archive into `deploy/backups/` |

**Testing the stack on your own computer:** set `DOMAIN=localhost` in `.env` and open `https://localhost`. The browser warns about the certificate the first time, because Caddy uses its own local certificate for `localhost`.
