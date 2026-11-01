// Keep APP_VERSION equal to "version" in app.json. The server can refuse old versions
// (MOBILE_MIN_VERSION setting) after breaking changes.
export const APP_VERSION = '1.0.0';
// Shown on the sign-in screen the first time. Use your computer's Wi-Fi IP while testing
// (e.g. http://192.168.1.20:8000) — not "localhost", which means the phone itself.
export const DEFAULT_SERVER = 'http://192.168.1.20:8000';
export const SYNC_EVERY_MS = 2 * 60 * 1000;
