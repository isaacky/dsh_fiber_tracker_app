import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { api } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { Modal, notifyError, toast } from './ui.jsx';

const ALL = ['pm', 'supervisor', 'subcontractor', 'inspector', 'finance', 'icta', 'noc', 'technician'];
const MAINT = ['pm', 'noc', 'technician', 'supervisor', 'subcontractor'];
export const NAV = [
  { grp: 'Overview' },
  { to: '/', label: 'Dashboard', roles: ALL, end: true },
  { to: '/hubs', label: 'Hubs & institutions', roles: ALL },
  { grp: 'Field operations' },
  { to: '/logs', label: 'Daily build log', roles: ['pm', 'supervisor', 'subcontractor', 'inspector', 'finance', 'icta'] },
  { to: '/materials', label: 'Materials', roles: ['pm', 'supervisor', 'subcontractor', 'finance'] },
  { to: '/manpower', label: 'Manpower', roles: ['pm', 'supervisor', 'subcontractor', 'finance', 'icta'] },
  { to: '/equipment', label: 'Equipment', roles: ALL },
  { grp: 'Quality & finance' },
  { to: '/inspections', label: 'Inspections', roles: ALL },
  { to: '/invoices', label: 'Invoices', roles: ['pm', 'finance', 'icta'] },
  { grp: 'Maintenance' },
  { to: '/maintenance/dashboard', label: 'Maintenance overview', roles: ['pm', 'noc'] },
  { to: '/maintenance', label: 'Fault tickets', roles: MAINT, end: true },
  { to: '/maintenance/preventive', label: 'Preventive maintenance', roles: MAINT },
  { grp: 'Admin' },
  { to: '/imports', label: 'Data imports (CSV / SAP)', roles: ['pm', 'finance'] },
  { to: '/settings', label: 'Settings & users', roles: ['pm', 'finance'] },
];

function Logo() {
  return (
    <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
      <rect width="34" height="34" rx="9" fill="var(--accent)" />
      <path d="M7 24c5-10 15-10 20-14M7 18c4-5 9-6 13-6M12 27c4-6 10-8 15-8" stroke="var(--accent-ink)" strokeWidth="2" fill="none" strokeLinecap="round" />
      <circle cx="27" cy="10" r="2.4" fill="var(--accent-ink)" />
    </svg>
  );
}

function ChangePassword({ onClose }) {
  const [f, setF] = useState({ old_password: '', new_password: '', repeat: '' });
  const [err, setErr] = useState('');
  const save = async () => {
    setErr('');
    if (f.new_password !== f.repeat) { setErr('The new passwords do not match.'); return; }
    try {
      await api('/auth/password/change/', { method: 'POST', body: { old_password: f.old_password, new_password: f.new_password } });
      toast('Password changed');
      onClose();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  const field = (k, l) => <label>{l}<input type="password" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>;
  return (
    <Modal title="Change password" onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Change password</button></>}>
      <div className="form" style={{ gridTemplateColumns: '1fr' }}>
        {field('old_password', 'Current password')}{field('new_password', 'New password (at least 8 characters)')}{field('repeat', 'Repeat new password')}
      </div>
    </Modal>
  );
}

/** Unread count, refreshed every minute, when the tab regains focus and when the inbox changes. */
function useUnread() {
  const [n, setN] = useState(0);
  const last = useRef(null);
  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await api('/notifications/unread_count/');
        if (!alive) return;
        if (last.current !== null && r.unread > last.current) {
          const latest = await api('/notifications/', { params: { unread: 1, page_size: 1 } });
          if (alive && latest.results?.[0]) toast(latest.results[0].title, 'info');
        }
        last.current = r.unread;
        setN(r.unread);
      } catch { /* offline or signed out: try again next time */ }
    };
    load();
    const t = setInterval(load, 60000);
    window.addEventListener('focus', load);
    window.addEventListener('fbt:notifications-changed', load);
    return () => { alive = false; clearInterval(t); window.removeEventListener('focus', load); window.removeEventListener('fbt:notifications-changed', load); };
  }, []);
  return n;
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [pwOpen, setPwOpen] = useState(false);
  const unread = useUnread();
  const items = [
    <NavLink key="/notifications" to="/notifications" className="nav-notif">
      Notifications{unread > 0 && <span className="badge" aria-label={`${unread} unread`}>{unread > 99 ? '99+' : unread}</span>}
    </NavLink>,
  ];
  let pending = null;
  NAV.forEach((n) => {
    if (n.grp) { pending = n.grp; return; }
    if (!hasRole(user, ...n.roles)) return;
    if (pending) { items.push(<div className="grp" key={pending}>{pending}</div>); pending = null; }
    items.push(<NavLink key={n.to} to={n.to} end={n.end}>{n.label}</NavLink>);
  });
  return (
    <div className="app">
      <aside>
        <div className="brand"><Logo /><div><b>Fibre Build Tracker</b><small>ICTA National Fibre Programme</small></div></div>
        <nav>{items}</nav>
        <div className="whoami">
          <b>{user.full_name}</b>
          {user.role_label}{user.subcontractor_name ? ` · ${user.subcontractor_name}` : ''}
          <div style={{ marginTop: 8 }} className="row">
            {user.effective_role === 'pm' && <a className="btn sm" href="/admin/" target="_blank" rel="noreferrer">Admin</a>}
            <button className="btn sm" onClick={() => setPwOpen(true)}>Password</button>
            <button className="btn sm" onClick={() => { logout(); toast('Signed out', 'info'); }}>Sign out</button>
          </div>
        </div>
      </aside>
      <main><Outlet /></main>
      {pwOpen && <ChangePassword onClose={() => setPwOpen(false)} />}
    </div>
  );
}
