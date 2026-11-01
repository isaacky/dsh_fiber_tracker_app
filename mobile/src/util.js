export function uuid() {
  // RFC 4122 v4 — good enough for idempotency keys.
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export const nowIso = () => new Date().toISOString();

export function localDate(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function fmt(n, d = 0) {
  if (n === null || n === undefined || n === '' || Number.isNaN(Number(n))) return '—';
  return Number(n).toLocaleString('en-KE', { minimumFractionDigits: d, maximumFractionDigits: d });
}

export function when(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export function ago(iso) {
  if (!iso) return 'never';
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  if (m < 48 * 60) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} days ago`;
}

export function duration(min) {
  const m = Math.abs(Math.round(min));
  if (m < 60) return `${m} min`;
  if (m < 2880) return `${Math.floor(m / 60)} h ${m % 60 ? `${m % 60} min` : ''}`.trim();
  return `${Math.round(m / 1440)} days`;
}

/** Countdown text for a due time. */
export function dueText(due, doneAt) {
  if (!due) return { text: '—', tone: 'muted' };
  const dueT = new Date(due).getTime();
  if (doneAt) return new Date(doneAt).getTime() > dueT ? { text: 'Target missed', tone: 'bad' } : { text: 'Target met', tone: 'good' };
  const left = (dueT - Date.now()) / 60000;
  if (left < 0) return { text: `Overdue ${duration(left)}`, tone: 'bad' };
  return { text: `${duration(left)} left`, tone: left < 60 ? 'warn' : 'info' };
}

/** -1 if a < b, 0 equal, 1 if a > b ("1.2.0" style). */
export function cmpVersion(a, b) {
  const pa = String(a || '0').split('.').map(Number);
  const pb = String(b || '0').split('.').map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i += 1) {
    const d = (pa[i] || 0) - (pb[i] || 0);
    if (d) return d < 0 ? -1 : 1;
  }
  return 0;
}

export const coord = (v) => (v === null || v === undefined ? null : Number(v).toFixed(6));
