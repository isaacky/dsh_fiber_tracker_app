# Fibre Field — Android app for crews, supervisors, inspectors and technicians

Built with Expo (React Native) in plain JavaScript. It talks to the same Django API as the website.

## What it does
- **Works offline.** At sign-in, and on every sync, the app downloads your hubs, materials, checklists and maintenance jobs. Everything you record is saved on the phone first, in an *upload queue*, and sent automatically when there is signal. Sync runs every 2 minutes, when the app is opened, and when you tap **Sync now**.
- **Daily build log:** hub (searchable), activity, core count, km, casuals and staff, and materials (suggested from the km, editable). GPS is taken automatically, and you can add photos.
- **Install equipment with the camera** (PM, supervisors, subcontractors):
  - Scan the barcode or QR on an ONU, OLT, WAC, AP or UPS label. Labels have several barcodes, so the app lists what it read, with the serial first and the MAC address and part number marked "not the serial". The crew taps the right one, or types it with **Type it instead**.
  - The app then says whether the unit is in store (it will be marked installed), new (enter its type and model, with models used before offered as buttons), already installed, faulty, or booked to another hub.
  - An ONU must be linked to its institution. GPS and an optional photo of the label are saved with the installation.
  - Installations work offline. After saving, the form is ready for the next unit, so a crew can scan a whole hub in one go.
  - GPON serials match however they are printed: `HWTC1A2B3C4D` and `48575443 1A2B3C4D` are the same unit.
- **Approve build logs** (supervisors and PM). This needs signal. Nobody can approve their own log.
- **Inspections on a tablet:** pre-commissioning and commissioning checklists with Pass / Fail / N/A buttons, a remark and photos per item, and on-screen signatures from the inspector and the ICTA witness.
- **Maintenance jobs** (technicians, supervisors, subcontractors, NOC):
  - Fault tickets: directions to the hub, en route, arrived (GPS and time recorded for the response target), service restored (with root cause), notes, materials used, equipment swaps (scan the faulty unit and the new one), and photos.
  - Preventive visits: the checklist with photos. Any failed item creates a follow-up ticket.
- **Safe retries:** every record carries an ID made on the phone, so a retry after a dropped connection never creates duplicates.
- **Rejected items:** anything the server rejects (for example, an inspection on a hub that isn't fully built) appears under **Upload queue** with the reason. You can retry or delete it there.

## Run it on a phone (development)
You need Node 20+, the **Expo Go** app from the Play Store, and the phone and computer on the **same Wi-Fi**.

1. Start the backend so phones can reach it:
   ```bash
   cd ../backend
   python manage.py runserver 0.0.0.0:8000
   ```
   Find your computer's IP. On a Mac: System Settings → Wi-Fi → Details, e.g. `192.168.1.20`.
2. Install and start the app:
   ```bash
   cd mobile
   npm install expo@latest   # first time only
   npm run deps              # installs the matching versions of the other packages
   npx expo start
   ```
3. Scan the QR code with Expo Go.
4. Sign in with server `http://<your-computer-IP>:8000` and a demo user, e.g. `tech1`, `supervisor1`, `sub1` or `inspector` (password `demo1234`).

## Build an installable APK (no Play Store needed)
```bash
npm install -g eas-cli
eas login                      # free Expo account
eas build -p android --profile preview
```
EAS builds in the cloud and gives you a link to the `.apk`. Share it with crews, who install it after allowing "install unknown apps". For the Play Store, use `--profile production`, which produces an `.aab` file.

**Before giving the app to crews:**
- Put the real server on **HTTPS**, e.g. `https://fibre.yourcompany.co.ke`, and type that address at sign-in.
- Keep `version` in `app.json` and `APP_VERSION` in `src/config.js` equal.
- Raise `MOBILE_MIN_VERSION` on the server to force old app versions to update. They keep their unsent work but stop syncing until updated.

## Files
- `src/db.js` — on-phone storage (SQLite): cached data, the upload queue, and photos waiting to send.
- `src/sync.js` — sends the queue in order, then photos and signatures, then refreshes the cached data.
- `src/api.js` — server address and sign-in tokens, stored in the phone's secure storage.
- `src/media.js` — camera (photos resized to about 1600 px, JPEG) and GPS.
- `src/screens/` — the screens.
