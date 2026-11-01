// Sync engine: sends the outbox in order, then photos/signatures, then refreshes the
// cached server data. Safe to call often — it never runs twice at once, and the server
// ignores repeats (every record carries a client_id).
import { api, ApiError, OfflineError } from './api';
import { APP_VERSION } from './config';
import * as D from './db';
import { cmpVersion, coord } from './util';

let state = { running: false, online: null, lastSync: null, lastError: null, pending: 0, photos: 0, failed: 0, blocked: false };
const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  fn(state);
  return () => listeners.delete(fn);
}
function set(patch) {
  state = { ...state, ...patch };
  listeners.forEach((fn) => fn(state));
}
export function getSyncState() { return state; }

export async function refreshCounts(userId) {
  if (userId) set(await D.counts(userId));
}

/** Errors that will never succeed by retrying (validation, permission) → mark failed for the user to fix. */
function permanent(e) {
  return e instanceof ApiError && e.status >= 400 && e.status < 500 && ![401, 408, 429].includes(e.status);
}

export async function fetchBootstrap() {
  const data = await api('/mobile/bootstrap/', { timeout: 60000 });
  const blocked = cmpVersion(APP_VERSION, data.min_app_version) < 0;
  await D.kvSet('bootstrap', { ...data, fetched_at: new Date().toISOString() });
  set({ blocked });
  return data;
}

export async function syncAll(userId) {
  if (!userId || state.running) return state;
  set({ running: true, lastError: null });
  let offline = false;
  try {
    if (state.blocked) throw new Error('This app version is too old — install the latest version before syncing.');

    for (const item of await D.pendingOutbox(userId)) {
      try {
        const res = await api(item.path, { method: item.method, body: JSON.parse(item.body), timeout: 45000 });
        await D.markSent(item.id, res && typeof res.id === 'number' ? res.id : null);
      } catch (e) {
        if (e instanceof OfflineError) { offline = true; break; }
        if (permanent(e)) await D.markFailed(item.id, e.message);
        else { await D.bumpAttempt(item.id, e.message); if (e instanceof ApiError && e.status === 401) break; }
      }
    }

    if (!offline) {
      for (const p of await D.pendingPhotos(userId)) {
        let targetId = p.target_id;
        if (!targetId && p.parent_client_id) {
          const parent = await D.outboxByClientId(p.parent_client_id);
          if (!parent) { await D.photoFailed(p.id, 'The record this belongs to was deleted.'); continue; }
          if (!parent.server_id) continue; // parent not sent yet (or failed) — try later
          targetId = parent.server_id;
        }
        const body = {
          client_id: p.client_id, target_type: p.target_type, target_id: targetId, kind: p.kind,
          caption: p.caption || '', taken_at: p.taken_at, latitude: coord(p.latitude), longitude: coord(p.longitude),
          checklist_item: p.item_id || null,
        };
        if (p.kind === 'photo') body.image_base64 = p.data;
        else Object.assign(body, { strokes: JSON.parse(p.strokes || '[]'), signer_name: p.signer_name || '', signer_role: p.signer_role || '' });
        try {
          await api('/attachments/', { method: 'POST', body, timeout: 120000 });
          await D.photoSent(p.id);
        } catch (e) {
          if (e instanceof OfflineError) { offline = true; break; }
          if (permanent(e)) await D.photoFailed(p.id, e.message);
          else await D.photoBump(p.id, e.message);
        }
      }
    }

    if (!offline) {
      try { await fetchBootstrap(); } catch (e) { if (e instanceof OfflineError) offline = true; else throw e; }
    }
    if (!offline) await D.prune();
    set({ online: !offline, lastSync: offline ? state.lastSync : new Date().toISOString() });
  } catch (e) {
    set({ lastError: e.message });
  } finally {
    set({ running: false });
    await refreshCounts(userId);
  }
  return state;
}
