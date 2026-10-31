import { useEffect } from 'react';

export const CORES = [96, 48, 24, 12, 2];
export const coreLabel = (c) => (Number(c) === 2 ? '2-core drop' : `${c}-core`);

export const HUB_STATUS = [
  ['not_started', 'Not started', ''],
  ['in_progress', 'In progress', 'info'],
  ['built', 'Built', 'warn'],
  ['pre_commissioned', 'Pre-commissioned', 'warn'],
  ['commissioned', 'Commissioned', 'good'],
  ['invoiced', 'Invoiced', 'good'],
  ['paid', 'Paid', 'good'],
];
const PILL_CLASS = {
  ...Object.fromEntries(HUB_STATUS.map(([k, , c]) => [k, c])),
  submitted: 'info', approved: 'good', rejected: 'crit', draft: '', paid: 'good',
  passed: 'good', failed: 'crit', online: 'good', installed: 'info', configured: 'info', in_store: '', faulty: 'crit',
};

export const fmt = (n, d = 0) =>
  n === null || n === undefined || Number.isNaN(Number(n))
    ? '—'
    : Number(n).toLocaleString('en-KE', { minimumFractionDigits: d, maximumFractionDigits: d });
export const money = (n) => `KES ${fmt(n, 0)}`;
export const moneyShort = (n) => {
  const v = Number(n || 0);
  if (Math.abs(v) >= 1e9) return `KES ${fmt(v / 1e9, 2)} B`;
  if (Math.abs(v) >= 1e6) return `KES ${fmt(v / 1e6, 1)} M`;
  return money(v);
};
export const shortDate = (s) => (s ? new Date(`${s}T00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '—');
export const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD in local time

export function Pill({ status, children }) {
  return <span className={`pill ${PILL_CLASS[status] ?? ''}`}>{children ?? status}</span>;
}

export function Kpi({ label, value, unit, foot, pct }) {
  return (
    <div className="card kpi">
      <div className="lab">{label}</div>
      <div className="val num">{value}{unit && <small>{unit}</small>}</div>
      {pct !== undefined && pct !== null && (
        <div className="meter"><i style={{ width: `${Math.max(0, Math.min(100, pct * 100))}%` }} /></div>
      )}
      {foot && <div className="foot">{foot}</div>}
    </div>
  );
}

export function Meter({ value }) {
  return (
    <div title={`${fmt(value * 100, 1)}%`}>
      <div className="meter" style={{ margin: '6px 0 2px' }}><i style={{ width: `${Math.min(100, value * 100)}%` }} /></div>
      <span className="muted num small">{fmt(value * 100, 0)}%</span>
    </div>
  );
}

export function Loading({ what = '' }) {
  return <div className="empty">Loading{what ? ` ${what}` : ''}…</div>;
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="banner warn error">{error.message || String(error)}</div>;
}

export function Empty({ children }) {
  return <div className="empty">{children}</div>;
}

export function Modal({ title, onClose, children, actions, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" style={wide ? { width: 'min(1000px,100%)' } : undefined}>
        {title && <h2>{title}</h2>}
        {children}
        {actions && <div className="actions">{actions}</div>}
      </div>
    </div>
  );
}

export function PageHead({ title, sub, children }) {
  return (
    <div className="topbar">
      <div><h1>{title}</h1>{sub && <div className="sub">{sub}</div>}</div>
      <div className="row">{children}</div>
    </div>
  );
}

export function toast(msg) {
  const t = document.createElement('div');
  t.className = 'toast';
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2400);
}

export function Select({ value, onChange, options, placeholder, ...rest }) {
  return (
    <select value={value ?? ''} onChange={(e) => onChange(e.target.value)} {...rest}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => (
        <option key={o.value} value={o.value}>{o.label}</option>
      ))}
    </select>
  );
}
