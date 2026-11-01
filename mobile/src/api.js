// Talks to the Django API. Tokens and the server address live in the phone's secure storage.
import * as SecureStore from 'expo-secure-store';

let server = null;
let tokens = null;
let onSessionExpired = null;

export class ApiError extends Error {
  constructor(status, data) {
    super(errorText(data) || `Request failed (${status})`);
    this.status = status;
    this.data = data;
  }
}
/** No network / server unreachable — the action stays queued. */
export class OfflineError extends Error {}

export function errorText(data) {
  if (!data) return '';
  if (typeof data === 'string') return data;
  if (Array.isArray(data)) return data.map(errorText).join('\n');
  if (data.detail) return errorText(data.detail);
  return Object.entries(data)
    .map(([k, v]) => (k === 'non_field_errors' ? errorText(v) : `${k.replace(/_/g, ' ')}: ${errorText(v)}`))
    .join('\n');
}

export async function loadSession() {
  server = await SecureStore.getItemAsync('server');
  try { tokens = JSON.parse((await SecureStore.getItemAsync('tokens')) || 'null'); } catch { tokens = null; }
  return { server, signedIn: !!tokens };
}
export function getServer() { return server; }
export async function setServer(url) {
  server = String(url || '').trim().replace(/\/+$/, '').replace(/\/api$/, '');
  if (server && !/^https?:\/\//.test(server)) server = `http://${server}`;
  await SecureStore.setItemAsync('server', server);
  return server;
}
async function saveTokens(t) {
  tokens = t;
  if (t) await SecureStore.setItemAsync('tokens', JSON.stringify(t));
  else await SecureStore.deleteItemAsync('tokens');
}
export function setOnSessionExpired(fn) { onSessionExpired = fn; }

async function rawFetch(path, { method = 'GET', body, timeout = 30000, auth = true } = {}) {
  if (!server) throw new OfflineError('No server address set.');
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  const headers = { Accept: 'application/json' };
  if (auth && tokens?.access) headers.Authorization = `Bearer ${tokens.access}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  try {
    return await fetch(`${server}/api${path}`, {
      method, headers, body: body !== undefined ? JSON.stringify(body) : undefined, signal: ctrl.signal,
    });
  } catch (e) {
    throw new OfflineError('Cannot reach the server — you may be offline.');
  } finally {
    clearTimeout(timer);
  }
}

async function readJson(res) {
  const text = await res.text();
  try { return text ? JSON.parse(text) : null; } catch { return { detail: text.slice(0, 300) }; }
}

async function refreshAccess() {
  if (!tokens?.refresh) return false;
  const res = await rawFetch('/auth/refresh/', { method: 'POST', body: { refresh: tokens.refresh }, auth: false });
  if (!res.ok) return false;
  const d = await res.json();
  await saveTokens({ ...tokens, access: d.access });
  return true;
}

export async function api(path, opts = {}) {
  let res = await rawFetch(path, opts);
  if (res.status === 401 && tokens?.refresh) {
    if (await refreshAccess()) res = await rawFetch(path, opts);
    else {
      await saveTokens(null);
      onSessionExpired?.();
      throw new ApiError(401, { detail: 'Your session has expired — sign in again. Unsent work is kept on the phone.' });
    }
  }
  const data = await readJson(res);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export async function login(username, password) {
  const res = await rawFetch('/auth/token/', { method: 'POST', body: { username, password }, auth: false });
  const data = await readJson(res);
  if (!res.ok) throw new ApiError(res.status, res.status === 401 ? { detail: 'Wrong username or password.' } : data);
  await saveTokens(data);
}

export async function logout() { await saveTokens(null); }

export function mediaUrl(url) {
  if (!url) return null;
  return /^https?:/.test(url) ? url : `${server}${url}`;
}
