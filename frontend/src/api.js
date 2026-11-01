// Small fetch wrapper: JWT auth with automatic refresh, JSON in/out, readable errors.
import { useCallback, useEffect, useState } from 'react';

const BASE = import.meta.env.VITE_API_URL || '/api';
const KEY = 'fbt.tokens';

let tokens = null;
try { tokens = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { tokens = null; }

export function getTokens() { return tokens; }
export function setTokens(t) {
  tokens = t;
  try { t ? localStorage.setItem(KEY, JSON.stringify(t)) : localStorage.removeItem(KEY); } catch { /* private mode */ }
}

export class ApiError extends Error {
  constructor(status, data) {
    super(errorText(data) || `Request failed (${status})`);
    this.status = status;
    this.data = data;
  }
}

export function errorText(data) {
  if (!data) return '';
  if (typeof data === 'string') return data;
  if (Array.isArray(data)) return data.map(errorText).join('\n');
  if (data.detail) return errorText(data.detail);
  return Object.entries(data)
    .map(([k, v]) => (k === 'non_field_errors' ? errorText(v) : `${k.replace(/_/g, ' ')}: ${errorText(v)}`))
    .join('\n');
}

async function refreshAccess() {
  if (!tokens?.refresh) return false;
  const res = await fetch(`${BASE}/auth/refresh/`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh: tokens.refresh }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  setTokens({ ...tokens, access: data.access });
  return true;
}

function buildUrl(path, params) {
  const url = new URL(BASE + path, window.location.origin);
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v);
  });
  return url;
}

export async function api(path, { method = 'GET', body, params, raw = false } = {}) {
  const url = buildUrl(path, params);
  const send = () => {
    const headers = {};
    if (tokens?.access) headers.Authorization = `Bearer ${tokens.access}`;
    let payload;
    if (body instanceof FormData) payload = body;
    else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
    return fetch(url, { method, headers, body: payload });
  };
  let res = await send();
  if (res.status === 401 && tokens?.refresh) {
    if (await refreshAccess()) res = await send();
    else { setTokens(null); window.dispatchEvent(new Event('fbt:logout')); }
  }
  if (raw) return res;
  if (!res.ok) {
    let data;
    try { data = await res.json(); } catch { data = { detail: res.statusText }; }
    throw new ApiError(res.status, data);
  }
  if (res.status === 204) return null;
  return res.json();
}

/** Fetch every row of a list endpoint (unwraps pagination). */
export async function apiList(path, params) {
  const data = await api(path, { params: { page_size: 5000, ...params } });
  return Array.isArray(data) ? data : data.results;
}

/** Download a file from an authenticated endpoint. */
export async function download(path, params, fallbackName) {
  const res = await api(path, { params, raw: true });
  if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => null));
  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') || '';
  const name = (cd.match(/filename="?([^"]+)"?/) || [])[1] || fallbackName;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/** React hook: GET `path` (skipped when path is null), re-run when params change. */
export function useApi(path, params) {
  const key = JSON.stringify([path, params || {}]);
  const [state, setState] = useState({ data: null, loading: !!path, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) { setState({ data: null, loading: false, error: null }); return undefined; }
    let alive = true;
    setState((s) => ({ ...s, loading: true }));
    api(path, { params })
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((error) => alive && setState({ data: null, loading: false, error }));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}

/**
 * Server-side paginated list:  const logs = usePaged('/logs/', filters);
 * -> { rows, count, loading, error, reload, pager }   (pass `pager` to <Pager {...pager} />)
 * Page resets to 1 whenever the filters change.
 */
export function usePaged(path, params, initialSize = 50) {
  const key = JSON.stringify(params || {});
  const [state, setState] = useState({ key, page: 1 });
  const [pageSize, setPageSize] = useState(initialSize);
  const page = state.key === key ? state.page : 1;
  const res = useApi(path, path ? { ...params, page, page_size: pageSize } : null);
  const count = res.data?.count ?? 0;
  // If rows were removed and the page is now past the end, step back.
  useEffect(() => {
    if (res.error?.status === 404 && page > 1) setState({ key, page: 1 });
  }, [res.error, page, key]);
  return {
    ...res,
    rows: res.data?.results || [],
    count,
    pager: {
      page, pageSize, count,
      onPage: (p) => setState({ key, page: p }),
      onPageSize: (n) => { setPageSize(n); setState({ key, page: 1 }); },
    },
  };
}
