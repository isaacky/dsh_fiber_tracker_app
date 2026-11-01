import { useEffect, useMemo, useRef, useState } from 'react';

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
  n === null || n === undefined || n === '' || Number.isNaN(Number(n))
    ? '—'
    : Number(n).toLocaleString('en-KE', { minimumFractionDigits: d, maximumFractionDigits: d });
export const money = (n) => `KES ${fmt(n, 0)}`;
export const moneyShort = (n) => {
  const v = Number(n || 0);
  if (Math.abs(v) >= 1e9) return `KES ${fmt(v / 1e9, 2)} B`;
  if (Math.abs(v) >= 1e6) return `KES ${fmt(v / 1e6, 1)} M`;
  return money(v);
};
export const shortDate = (s) => (s ? new Date(`${String(s).slice(0, 10)}T00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '—');
export const dateTime = (s) => (s ? new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—');
export const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD in local time

/* ------------------------------------------------------------------ icons */
const svg = (d, size = 16) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
export const IconEye = () => svg(<><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>);
export const IconCheck = () => svg(<path d="M20 6 9 17l-5-5" />);
export const IconX = () => svg(<><path d="M18 6 6 18" /><path d="m6 6 12 12" /></>);
export const IconEdit = () => svg(<><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" /></>);
const IconInfo = () => svg(<><circle cx="12" cy="12" r="10" /><path d="M12 16v-4M12 8h.01" /></>);

/* ------------------------------------------------------------------ toasts
   toast('Saved')                      -> green success
   toast('Something odd', 'warn')     -> amber
   notifyError(err)                    -> red, uses the API error text            */
let toastRoot = null;
function ensureToastRoot() {
  if (!toastRoot || !document.body.contains(toastRoot)) {
    toastRoot = document.createElement('div');
    toastRoot.className = 'toasts';
    toastRoot.setAttribute('role', 'status');
    toastRoot.setAttribute('aria-live', 'polite');
    document.body.appendChild(toastRoot);
  }
  return toastRoot;
}
export function toast(message, type = 'success', ms) {
  const root = ensureToastRoot();
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  const icon = document.createElement('span');
  icon.className = 'ticon';
  icon.textContent = type === 'error' ? '!' : type === 'warn' ? '!' : type === 'info' ? 'i' : '✓';
  const text = document.createElement('div');
  text.className = 'tmsg';
  text.textContent = message;
  const close = document.createElement('button');
  close.className = 'tclose';
  close.setAttribute('aria-label', 'Dismiss');
  close.textContent = '×';
  const remove = () => { t.classList.add('out'); setTimeout(() => t.remove(), 200); };
  close.onclick = remove;
  t.append(icon, text, close);
  root.appendChild(t);
  setTimeout(remove, ms ?? (type === 'error' ? 8000 : 4500));
}
export function notifyError(err) {
  toast(err?.message || String(err || 'Something went wrong'), 'error');
}

/* ------------------------------------------------------------------ dialogs
   const reason = await ask({ title: 'Reject log', label: 'Reason', required: true });
   const ok = await confirmDialog({ title: 'Delete region?', message: '...', danger: true });   */
let dialogSetter = null;
export function ask(opts) {
  return new Promise((resolve) => dialogSetter?.({ ...opts, input: true, resolve }));
}
export function confirmDialog(opts) {
  return new Promise((resolve) => dialogSetter?.({ ...opts, input: false, resolve }));
}
export function DialogHost() {
  const [d, setD] = useState(null);
  const [value, setValue] = useState('');
  useEffect(() => { dialogSetter = (x) => { setValue(x.initial || ''); setD(x); }; return () => { dialogSetter = null; }; }, []);
  if (!d) return null;
  const done = (result) => { d.resolve(result); setD(null); };
  const ok = () => {
    if (d.input) { if (d.required && !value.trim()) return; done(value.trim()); } else done(true);
  };
  return (
    <Modal title={d.title} onClose={() => done(d.input ? null : false)}
      actions={<><button className="btn" onClick={() => done(d.input ? null : false)}>Cancel</button>
        <button className={`btn ${d.danger ? 'dangerfill' : 'pri'}`} disabled={d.input && d.required && !value.trim()} onClick={ok}>{d.confirmText || 'OK'}</button></>}>
      {d.message && <p style={{ marginTop: 0 }}>{d.message}</p>}
      {d.input && (
        <div className="form" style={{ gridTemplateColumns: '1fr' }}>
          <label>{d.label}
            {d.multiline
              ? <textarea autoFocus value={value} placeholder={d.placeholder} onChange={(e) => setValue(e.target.value)} />
              : <input autoFocus value={value} placeholder={d.placeholder} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && ok()} />}
          </label>
        </div>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------------ basics */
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
      <div className="modal" role="dialog" aria-modal="true" style={wide ? { width: 'min(1000px,100%)' } : undefined}>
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

/* ------------------------------------------------------------------ searchable dropdown
   <SearchSelect value={id} onChange={setId} options={[{value, label, sub}]} placeholder="Search hubs…" /> */
export function SearchSelect({ value, onChange, options, placeholder = 'Type to search…', allowClear = true, style, disabled }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [hi, setHi] = useState(0);
  const box = useRef(null);
  const list = useRef(null);
  const selected = options.find((o) => String(o.value) === String(value ?? ''));

  useEffect(() => {
    const away = (e) => { if (box.current && !box.current.contains(e.target)) { setOpen(false); setQ(''); } };
    document.addEventListener('mousedown', away);
    return () => document.removeEventListener('mousedown', away);
  }, []);
  const filtered = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hits = words.length ? options.filter((o) => words.every((w) => `${o.label} ${o.sub || ''}`.toLowerCase().includes(w))) : options;
    return hits.slice(0, 300);
  }, [q, options]);
  useEffect(() => { list.current?.querySelector('.hi')?.scrollIntoView({ block: 'nearest' }); }, [hi]);

  const choose = (o) => { onChange(o ? o.value : ''); setOpen(false); setQ(''); };
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setHi((h) => Math.min(h + 1, filtered.length - 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
    else if (e.key === 'Enter') { if (open && filtered[hi]) { e.preventDefault(); choose(filtered[hi]); } }
    else if (e.key === 'Escape') { setOpen(false); setQ(''); }
    else if (e.key === 'Tab') { setOpen(false); setQ(''); }
  };
  return (
    <div className="ss" ref={box} style={style}>
      <input
        role="combobox" aria-expanded={open} aria-autocomplete="list" disabled={disabled}
        value={open ? q : selected?.label || ''}
        placeholder={selected ? selected.label : placeholder}
        onFocus={() => { setOpen(true); setHi(0); }}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setHi(0); }}
        onKeyDown={onKey}
      />
      {allowClear && selected && !open && !disabled && (
        <button type="button" className="ss-clear" onClick={() => choose(null)} aria-label="Clear selection">×</button>
      )}
      {open && (
        <div className="ss-menu" role="listbox" ref={list}>
          {filtered.length === 0 && <div className="ss-empty">No matches</div>}
          {filtered.map((o, i) => (
            <div key={o.value} role="option" aria-selected={String(o.value) === String(value)}
              className={`ss-opt${i === hi ? ' hi' : ''}${String(o.value) === String(value) ? ' sel' : ''}`}
              onMouseDown={(e) => { e.preventDefault(); choose(o); }} onMouseEnter={() => setHi(i)}>
              {o.label}{o.sub && <span className="muted small"> · {o.sub}</span>}
            </div>
          ))}
          {filtered.length === 300 && <div className="ss-empty">Keep typing to narrow the list…</div>}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ pagination */
export function Pager({ page, pageSize, count, onPage, onPageSize, sizes = [25, 50, 100, 200] }) {
  if (!count) return null;
  const pages = Math.max(1, Math.ceil(count / pageSize));
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(count, page * pageSize);
  const nums = [];
  for (let p = Math.max(1, page - 2); p <= Math.min(pages, page + 2); p += 1) nums.push(p);
  return (
    <div className="pager">
      <span className="muted small">{fmt(from)}–{fmt(to)} of {fmt(count)}</span>
      <span className="spacer" />
      {onPageSize && (
        <label className="small muted row" style={{ gap: 6 }}>Rows
          <select value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))} style={{ padding: '3px 6px' }}>
            {sizes.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
      )}
      <div className="row" style={{ gap: 4 }}>
        <button className="btn sm" disabled={page <= 1} onClick={() => onPage(1)} aria-label="First page">«</button>
        <button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">‹</button>
        {nums[0] > 1 && <span className="muted small">…</span>}
        {nums.map((p) => <button key={p} className={`btn sm${p === page ? ' pri' : ''}`} onClick={() => onPage(p)}>{p}</button>)}
        {nums[nums.length - 1] < pages && <span className="muted small">…</span>}
        <button className="btn sm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">›</button>
        <button className="btn sm" disabled={page >= pages} onClick={() => onPage(pages)} aria-label="Last page">»</button>
      </div>
    </div>
  );
}

/** Client-side paging for arrays already in memory. Resets to page 1 when `resetKey` changes. */
export function useClientPage(rows, initialSize = 25, resetKey = '') {
  const [state, setState] = useState({ key: resetKey, page: 1 });
  const [pageSize, setPageSize] = useState(initialSize);
  const all = rows || [];
  const pages = Math.max(1, Math.ceil(all.length / pageSize));
  const page = Math.min(state.key === resetKey ? state.page : 1, pages);
  return {
    rows: all.slice((page - 1) * pageSize, page * pageSize),
    pager: {
      page, pageSize, count: all.length,
      onPage: (p) => setState({ key: resetKey, page: p }),
      onPageSize: (n) => { setPageSize(n); setState({ key: resetKey, page: 1 }); },
    },
  };
}
