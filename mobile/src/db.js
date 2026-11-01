// On-phone storage (SQLite). Everything the crew records is written here first, then the
// sync engine sends it. Nothing is lost if the phone is offline or the app is closed.
import * as SQLite from 'expo-sqlite';

let dbPromise = null;

export function db() {
  if (!dbPromise) {
    dbPromise = (async () => {
      const d = await SQLite.openDatabaseAsync('fibre-field.db');
      await d.execAsync(`
        PRAGMA journal_mode = WAL;
        CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY NOT NULL, v TEXT);
        CREATE TABLE IF NOT EXISTS outbox (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL,
          client_id TEXT UNIQUE NOT NULL,
          kind TEXT NOT NULL,
          method TEXT NOT NULL DEFAULT 'POST',
          path TEXT NOT NULL,
          body TEXT NOT NULL,
          label TEXT,
          status TEXT NOT NULL DEFAULT 'pending',
          error TEXT,
          server_id INTEGER,
          attempts INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL,
          sent_at TEXT
        );
        CREATE TABLE IF NOT EXISTS photos (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL,
          client_id TEXT UNIQUE NOT NULL,
          parent_client_id TEXT,
          target_type TEXT NOT NULL,
          target_id INTEGER,
          kind TEXT NOT NULL DEFAULT 'photo',
          data TEXT,
          strokes TEXT,
          signer_name TEXT,
          signer_role TEXT,
          item_id INTEGER,
          caption TEXT,
          latitude REAL,
          longitude REAL,
          taken_at TEXT,
          status TEXT NOT NULL DEFAULT 'pending',
          error TEXT,
          attempts INTEGER NOT NULL DEFAULT 0
        );
      `);
      return d;
    })();
  }
  return dbPromise;
}

/* ---------------- key/value cache (server data for offline use) */
export async function kvGet(k) {
  const r = await (await db()).getFirstAsync('SELECT v FROM kv WHERE k = ?', [k]);
  return r ? JSON.parse(r.v) : null;
}
export async function kvSet(k, v) {
  await (await db()).runAsync('INSERT OR REPLACE INTO kv (k, v) VALUES (?, ?)', [k, JSON.stringify(v)]);
}
/** Change cached server data locally so the screen reflects work done offline. */
export async function patchBootstrap(fn) {
  const data = await kvGet('bootstrap');
  if (!data) return null;
  const next = fn(data) || data;
  await kvSet('bootstrap', next);
  return next;
}

/* ---------------- outbox */
export async function queue(userId, { client_id, kind, method = 'POST', path, body, label }) {
  await (await db()).runAsync(
    'INSERT OR IGNORE INTO outbox (user_id, client_id, kind, method, path, body, label, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
    [userId, client_id, kind, method, path, JSON.stringify(body), label || '', new Date().toISOString()],
  );
}
export async function pendingOutbox(userId) {
  return (await db()).getAllAsync("SELECT * FROM outbox WHERE user_id = ? AND status = 'pending' ORDER BY id", [userId]);
}
export async function outboxByClientId(clientId) {
  return (await db()).getFirstAsync('SELECT * FROM outbox WHERE client_id = ?', [clientId]);
}
export async function listOutbox(userId, kind = null, limit = 100) {
  return kind
    ? (await db()).getAllAsync('SELECT * FROM outbox WHERE user_id = ? AND kind = ? ORDER BY id DESC LIMIT ?', [userId, kind, limit])
    : (await db()).getAllAsync('SELECT * FROM outbox WHERE user_id = ? ORDER BY id DESC LIMIT ?', [userId, limit]);
}
export async function markSent(id, serverId) {
  await (await db()).runAsync("UPDATE outbox SET status = 'sent', error = NULL, server_id = ?, sent_at = ? WHERE id = ?",
    [serverId ?? null, new Date().toISOString(), id]);
}
export async function markFailed(id, error) {
  await (await db()).runAsync("UPDATE outbox SET status = 'failed', error = ?, attempts = attempts + 1 WHERE id = ?", [error, id]);
}
export async function bumpAttempt(id, error) {
  await (await db()).runAsync('UPDATE outbox SET attempts = attempts + 1, error = ? WHERE id = ?', [error, id]);
}
export async function retryOutbox(id) {
  await (await db()).runAsync("UPDATE outbox SET status = 'pending', error = NULL WHERE id = ?", [id]);
  const row = await (await db()).getFirstAsync('SELECT client_id FROM outbox WHERE id = ?', [id]);
  if (row) await (await db()).runAsync("UPDATE photos SET status = 'pending', error = NULL WHERE parent_client_id = ? AND status = 'failed'", [row.client_id]);
}
export async function deleteOutbox(id) {
  const row = await (await db()).getFirstAsync('SELECT client_id FROM outbox WHERE id = ?', [id]);
  if (row) await (await db()).runAsync("DELETE FROM photos WHERE parent_client_id = ? AND status != 'sent'", [row.client_id]);
  await (await db()).runAsync('DELETE FROM outbox WHERE id = ?', [id]);
}

/* ---------------- photos & signatures */
export async function addPhoto(userId, p) {
  await (await db()).runAsync(
    `INSERT OR IGNORE INTO photos (user_id, client_id, parent_client_id, target_type, target_id, kind, data, strokes,
       signer_name, signer_role, item_id, caption, latitude, longitude, taken_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    [userId, p.client_id, p.parent_client_id || null, p.target_type, p.target_id || null, p.kind || 'photo',
      p.data || null, p.strokes ? JSON.stringify(p.strokes) : null, p.signer_name || null, p.signer_role || null,
      p.item_id || null, p.caption || null, p.latitude ?? null, p.longitude ?? null, p.taken_at || new Date().toISOString()],
  );
}
export async function pendingPhotos(userId) {
  return (await db()).getAllAsync("SELECT * FROM photos WHERE user_id = ? AND status = 'pending' ORDER BY id", [userId]);
}
export async function photoSent(id) {
  // drop the image data once on the server to free space on the phone
  await (await db()).runAsync("UPDATE photos SET status = 'sent', data = NULL, error = NULL WHERE id = ?", [id]);
}
export async function photoFailed(id, error) {
  await (await db()).runAsync("UPDATE photos SET status = 'failed', error = ?, attempts = attempts + 1 WHERE id = ?", [error, id]);
}
export async function photoBump(id, error) {
  await (await db()).runAsync('UPDATE photos SET attempts = attempts + 1, error = ? WHERE id = ?', [error, id]);
}

export async function counts(userId) {
  const d = await db();
  const o = await d.getFirstAsync(
    "SELECT SUM(status = 'pending') AS pending, SUM(status = 'failed') AS failed FROM outbox WHERE user_id = ?", [userId]);
  const p = await d.getFirstAsync(
    "SELECT SUM(status = 'pending') AS pending, SUM(status = 'failed') AS failed FROM photos WHERE user_id = ?", [userId]);
  return { pending: o?.pending || 0, failed: (o?.failed || 0) + (p?.failed || 0), photos: p?.pending || 0 };
}

/** Housekeeping: forget sent items older than 30 days. */
export async function prune() {
  const cutoff = new Date(Date.now() - 30 * 86400000).toISOString();
  const d = await db();
  await d.runAsync("DELETE FROM outbox WHERE status = 'sent' AND sent_at < ?", [cutoff]);
  await d.runAsync("DELETE FROM photos WHERE status = 'sent' AND taken_at < ?", [cutoff]);
}
