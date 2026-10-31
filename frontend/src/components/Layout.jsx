import { NavLink, Outlet } from 'react-router-dom';
import { hasRole, useAuth } from '../auth.jsx';

const ALL = ['pm', 'supervisor', 'subcontractor', 'inspector', 'finance', 'icta'];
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

export default function Layout() {
  const { user, logout } = useAuth();
  const items = [];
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
            <button className="btn sm" onClick={logout}>Sign out</button>
          </div>
        </div>
      </aside>
      <main><Outlet /></main>
    </div>
  );
}
