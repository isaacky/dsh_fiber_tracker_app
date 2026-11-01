# Fibre Build Tracker

This system manages the ICTA National Fibre Programme build: about 10,000 km of fibre to more than 5,447 institutions. It tracks:

- the daily build by core count (96, 48, 24, 12 and 2-core drop),
- materials issued and used,
- manpower (skilled and unskilled casuals, and subcontractor staff),
- equipment (OLT, ONU, WAC, access points, UPS),
- pre-commissioning and commissioning inspections run from checklists,
- invoices to ICTA for completed hubs.

**Stack:** Django 5.2 + Django REST Framework + PostgreSQL (one monolith) · React 18 (JavaScript) + Vite + Apache ECharts.

```
fibre-tracker/
├── backend/            Django project
│   ├── config/         settings, URLs
│   ├── accounts/       users, roles, permission rules
│   ├── network/        regions, counties, subcontractors, hubs (+ design km per core), institutions,
│   │                   hub progress & stage logic (services.py), setup/demo commands
│   ├── fieldwork/      daily build logs (+ materials used), material master, stock issues, equipment
│   ├── quality/        checklist templates, inspections (append-only)
│   ├── billing/        rate card, project settings, invoices + workflow (services.py)
│   ├── integrations/   CSV importers, SAP connector stub, sync_sap command
│   ├── dashboard/      aggregate endpoints for the dashboards
│   ├── maintenance/    fault tickets (SLA targets, timeline, swaps), preventive plans & visits
│   ├── attachments/    photos & signatures for logs, inspections, tickets and visits
│   ├── notifications/  in-app inbox, email + SMS (Africa's Talking), preferences, SLA warnings
│   ├── documents/      PDF invoices and inspection certificates
│   └── tests/          tests for the rules money and sign-off depend on
├── frontend/           React web app
├── mobile/             Android field app (Expo) — see mobile/README.md
└── deploy/            production server kit: Docker Compose, HTTPS (Caddy), scheduler, backups — see deploy/DEPLOY.md
```

## Running it locally

You need Python 3.11+ and Node 20+.

**Backend** (terminal 1):
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py makemigrations accounts network fieldwork quality billing integrations   # first time only, then commit them
python manage.py migrate
python manage.py seed_demo          # fictional demo data + demo logins
python manage.py runserver          # http://localhost:8000/api/  and  /admin/
pytest                              # run the tests
```

**Frontend** (terminal 2):
```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173  (proxies /api to :8000)
```

**Demo logins** (password `demo1234`): `pm`, `finance`, `inspector`, `icta`, `supervisor1`–`supervisor3`, `sub1`–`sub5`.
For a clean system, skip `seed_demo`. Instead run `python manage.py setup_defaults` and `python manage.py createsuperuser`.

**Updating an existing install** (after pulling new code):
```bash
cd backend && python manage.py migrate        # apply database changes
python manage.py seed_demo --wipe             # demo only: rebuild demo data
cd ../frontend && npm install                 # picks up new packages (e.g. Leaflet for the map)
```

**Production:** see [`deploy/DEPLOY.md`](deploy/DEPLOY.md). It covers one Ubuntu server with Docker, automatic HTTPS, the scheduler (notifications, SLA warnings, preventive visits), nightly backups, updates and restores. The health check is at `/api/health/`.

## Roles

| Role | Sees | Can do |
|---|---|---|
| Project manager | Everything, including internal costs | All admin; approve logs; record ICTA approval |
| Site supervisor | Hubs assigned to them | Record logs, approve/reject logs, add institutions, update equipment |
| Subcontractor | Their own hubs only, no costs | Record daily logs, update equipment |
| Inspector (QA) | All hubs | Run pre-commissioning / commissioning checklists |
| Finance | Everything, including costs | Import SAP CSVs, edit rate card, generate/submit invoices, mark paid |
| ICTA (client) | Progress, inspections, submitted invoices — **never internal costs** | Approve or reject invoices |

## Maintenance (internal)

Maintenance covers commissioned hubs and their equipment, and is for internal use only (ICTA has no access).

**Fault tickets:**
- The NOC/helpdesk raises a ticket with a priority, P1 to P4.
- The **SLA targets** in Settings set two deadlines from the time the fault was reported: be on site by, and restore by.
- The ticket moves through: assigned → en route → on site → service restored (with root cause) → closed by the NOC. Every step is kept on a timeline, with time and GPS.
- Technicians record the materials they use and swap faulty units by serial number. The removed unit is marked *faulty*.

**Preventive maintenance:**
- Each plan has a checklist and a frequency (e.g. a quarterly hub visit, a monthly route patrol).
- Visits are scheduled automatically for every commissioned hub. Run `python manage.py generate_pm_visits` daily, or use the button on the Preventive page.
- Any failed check raises a P4 follow-up ticket.

**Dashboard (PM/NOC):**
- % of tickets restored and reached within target,
- average time to restore,
- tickets raised vs restored,
- root causes and repeat-fault hubs,
- preventive visits completed.

**New roles:**
- **NOC / helpdesk:** raises, assigns and closes tickets, and manages plans.
- **Maintenance technician:** sees and works only the jobs assigned to them.

Demo logins: `noc`, `tech1`–`tech3`.

## Route lines (as-built and design)

Each hub has a **Routes & as-built** tab:

- **Import** a KML, KMZ, GPX or GeoJSON file (WGS84 latitude/longitude). Every import shows a preview on a map first.
  - Core counts are read from line names such as "48C", "24 core", "12F" or "drop"; you can set or change them before saving.
  - Choose **as-built** or **design**, and optionally **replace** the hub's existing lines of that type.
  - Points in the file become markers: closures, manholes, handholes, poles and cabinets are recognised from their names.
- **Mapped vs design vs logged** compares the km mapped in the drawing with the design km and with the km logged by crews. A gap over 10% is flagged.
- **Export KML** gives the hub's lines and points, coloured by core, for Google Earth or QGIS.
- The PM/ICTA dashboard map shows all lines (switch them off with "Route lines"). Colour = core count, dashed = design.

**CAD drawings (DWG/DXF) and shapefiles** must first be exported to KML in WGS84, from AutoCAD Map / Civil 3D (MAPEXPORT) or QGIS ("Save features as… → KML", CRS EPSG:4326). A file in UTM (Arc 1960 / zone 37S) is rejected with an explanation.

Lines are stored as GeoJSON coordinates in the database. Moving to PostGIS later won't change the screens or the API.

## PDF invoices and inspection certificates

PDFs are generated on the server (reportlab), so every copy looks the same.

- **Invoice PDF** (Invoices → Open → *Download PDF*, or *PDF* in the list):
  - letterhead with logo,
  - bill-to block, line items, retention, VAT and the total in words,
  - basis of claim citing the commissioning certificate,
  - bank details and a signature block,
  - annexes: km per core (design / approved / claimed), equipment serial numbers, institutions served.
  - Drafts and rejected invoices carry a watermark. ICTA can download submitted invoices only.
- **Certificate PDF** (any inspection → *PDF*):
  - A passed inspection gives a **pre-commissioning certificate** (`PCC-<hub>-<id>`) or a **commissioning certificate** (`CC-<hub>-<id>`).
  - A failed one gives an **inspection report** (`IR-…`) marked FAILED, which is never a certificate.
  - Every one includes the checklist results by section, remarks, the inspector and ICTA signatures drawn on the tablet (blank lines for wet signatures if not signed), and a photo page.
- Company name, address, KRA PIN, phone, email, **logo**, **bank details**, payment terms and the client address are set in **Settings**.

Endpoints: `invoices/{id}/pdf/`, `inspections/{id}/certificate/` (`?photos=0` leaves out the photo page), `settings/logo/` (POST a file / DELETE).

## Notifications (in-app, email, SMS)

Every user has a **Notifications** inbox (top of the menu, with an unread count). On that page each person chooses which messages also come by **email** or **SMS**, and enters their mobile number.

| Message | Goes to | Default |
|---|---|---|
| Build log rejected | the person who recorded it | email + SMS |
| Daily list of logs awaiting approval (after 17:00) | supervisors (their hubs), PM | email |
| Hub fully built, ready for pre-commissioning | inspectors, PM, hub supervisor | email + SMS |
| Passed pre-commissioning, ready for commissioning | inspectors, PM | email + SMS |
| Inspection failed (with the failed items) | hub supervisor, subcontractor, PM | email + SMS |
| Commissioned, ready to invoice | finance, PM | email |
| Invoice submitted | ICTA | email |
| Invoice approved / rejected / paid | finance, PM, whoever generated it | email (+ SMS for approved/rejected) |
| P1/P2 fault raised | NOC, PM | email + SMS (urgent) |
| Job assigned | the technician | email + SMS (urgent) |
| Ticket restored, waiting to close | NOC | email |
| SLA warning: 1 h before the restore target, and when it's missed | NOC, the technician, PM when missed | email + SMS (urgent) |

**How the rules work:**
- **No repeats:** each event is sent once per person.
- **Quiet hours:** non-urgent SMS created between 21:00 and 06:30 wait until the morning. Change this with `SMS_QUIET_HOURS`, or set it to empty to turn quiet hours off.
- **Retries:** a failed email or SMS is retried up to 5 times. Every attempt is logged in Admin → Deliveries.
- **Nothing is blocked:** a notification problem never stops a log, an inspection, an invoice or a ticket from saving.

**Schedule this every 5 minutes** (on the production server the `scheduler` container already does it). It sends retries and held SMS, the SLA warnings and the daily digest:
```
*/5 * * * *  cd /srv/fibre-tracker/backend && .venv/bin/python manage.py run_notifications
```
`python manage.py run_notifications --digest-now` sends today's approvals digest straight away.

**Turning on SMS (Africa's Talking):**
1. Create an account at africastalking.com. Test with the sandbox first: `AT_USERNAME=sandbox` and `AT_SANDBOX=1`.
2. For live SMS, create an app, top up airtime, and apply for an alphanumeric **sender ID** (e.g. `FIBRETRACK`). Approval by the networks takes a few days.
3. Set the environment variables, then restart:
```
SMS_BACKEND=africastalking   AT_USERNAME=<app username>   AT_API_KEY=<api key>   AT_SENDER_ID=FIBRETRACK
```
Until then `SMS_BACKEND=console` (the default) prints each SMS in the `runserver` terminal. Use **Send me a test message** on the Notifications page to check email and SMS end to end.

Email uses the same settings as password reset (below).

## Email (password reset)

Users can reset a forgotten password from the sign-in page. They get an emailed link that works once and expires after 24 hours. The PM can also send a reset link from **Settings → Users**, and signed-in users can change their own password from the sidebar.

In development, emails are printed in the `runserver` terminal. Copy the link from there. For real email, set these environment variables (Office 365 example):

```
EMAIL_HOST=smtp.office365.com   EMAIL_PORT=587   EMAIL_USE_TLS=1
EMAIL_HOST_USER=noreply@yourcompany.co.ke   EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL="Fibre Build Tracker <noreply@yourcompany.co.ke>"
FRONTEND_URL=https://fibre.yourcompany.co.ke      # used to build the link in the email
```

## Regions

Every hub has two regions:

- **ICTA administrative region** — ICTA's grouping, e.g. Kasarani is in "Nairobi & Central".
- **KPLC region** — the grouping used on site, e.g. Kasarani is in "Nairobi".

Both lists are managed in **Settings → Regions & targets**. The starting lists are placeholders, so rename them to match the official ones.

Each region can have a target in km and in institutions. Leave a target blank to use the total of the region's hubs.

The PM and ICTA dashboards show:

- a **map of hubs**. Clicking a hub shows its institution count, how many are connected, and its progress. Hubs need latitude/longitude.
- **statistics per region**, switchable between ICTA and KPLC regions.

## Business rules (enforced by the API)

- **Progress** counts only *cable installation* and *aerial stringing* km, capped per core at the design km. Rejected logs never count.
- **Hub stage** is always derived, never typed in: Not started → In progress → Built (100%) → Pre-commissioned → Commissioned → Invoiced → Paid.
- **Inspections:**
  - Pre-commissioning needs a fully built hub. Commissioning needs a passed pre-commissioning.
  - Every checklist item must be answered, and a Fail needs a remark.
  - Records cannot be edited. A failed hub is re-inspected with a new record.
  - When commissioning passes, institutions with an installed ONU are marked connected.
- **Invoices:**
  - Only commissioned hubs can be invoiced, one active invoice per hub.
  - Generation is refused while any build log on the hub is awaiting approval.
  - Quantities are approved km per core × rate card, plus installed OLT/WAC/ONU/AP × rate. Then less retention, plus VAT.
  - Workflow: Draft → Submitted → Approved (ICTA) → Paid, or Rejected (the hub can then be re-invoiced).
- **Daily logs:**
  - **Nobody can approve or reject a log they recorded themselves.** Another supervisor or the PM must review it, and bulk approval skips your own logs.
  - A log can't be in the future, and more than 50 km in a day is rejected.
  - Users can only log against hubs they're assigned to.
  - Casual labourers are recorded as **skilled** and **unskilled**, each costed at the subcontractor's own day rate (Settings → Subcontractors). Logs from before this change are counted as unskilled.
  - A log can be edited only while it's awaiting approval, and only by its author (the PM can always edit).
- **Audit history** is kept for logs, equipment and invoices (django-simple-history, visible in the admin).

## Materials, SAP and CSV

SAP owns the material master, unit costs and goods issues. Until the live connection is ready, export these from SAP as CSV and upload them on **Data imports**. Always run "Check only" first.

| Import | Columns |
|---|---|
| Material master & costs | `sap_material_number, name, unit, category, core, unit_cost, currency` |
| Stock issues (goods issues) | `date, reference, sap_material_number, quantity, subcontractor, hub_code, notes` |
| Hubs & design km | `code, name, county, admin_region, kplc_region, subcontractor, latitude, longitude, planned_96, planned_48, planned_24, planned_12, planned_2` |
| Institutions | `hub_code, name, category, latitude, longitude, contact_person, phone` |

Re-importing is safe:
- Materials are matched on SAP number.
- Stock issues are matched on reference + material.
- Hubs are matched on code, and institutions on hub + name.

Log entries store a snapshot of the unit cost at the time they were recorded, so later price changes don't rewrite history.

**Going live with SAP:**
1. Set `SAP_BASE_URL`, `SAP_USER`, `SAP_PASSWORD` and `SAP_CLIENT`.
2. Complete the field mapping in `integrations/sap.py`.
3. Schedule `python manage.py sync_sap`.

The SAP sync feeds the same importers as the CSV uploads, so the same validation applies.

## Main API endpoints (all under `/api/`)

- `auth/token/`, `auth/refresh/`, `auth/me/`, `auth/password/forgot|reset|change/`, `users/{id}/send_reset/`
- `regions/` (`?kind=admin|kplc`, with targets), `hubs/` (filters `admin_region`, `kplc_region`, `status`, `subcontractor`, `search`), `hubs/map/`, `hubs/options_list/`, `institutions/`
- `logs/` (+ `approve`, `reject`, `bulk_approve`, `export` CSV), `materials/` (+ `ledger`), `stock-issues/`
- `equipment/` (+ `summary`, `lookup?serial=`, `install` — used by the phone app's scanner; `?serial=` matches however the serial was scanned)
- `checklists/`, `inspections/` (+ `queue`)
- `invoices/` (+ `ready`, `preview`, `generate`, `submit`, `approve`, `reject`, `mark_paid`), `rate-items/`, `settings/`
- `imports/` (+ `kinds`, `template`, `upload`)
- `dashboard/summary|daily|progress|pipeline|manpower|costs|regions/`

## Next phases

1. ~~Field app~~ — done: see `mobile/`, including barcode scanning of serial numbers for installs and swaps. Next for the app: push notifications for new tickets.
2. ~~Route lines on maps~~ — done (KML/KMZ/GPX/GeoJSON import). Later: PostGIS for spatial queries such as distance from a fault to the nearest closure.
3. ~~PDF invoices and inspection certificates~~ — done. Later: a QR code on certificates for online verification, and sending invoices to ICTA by email.
4. Live SAP sync, plus optional posting of consumption back to SAP against WBS elements.
5. ~~Notifications by SMS or email~~ — done. Later: push notifications in the phone app.
