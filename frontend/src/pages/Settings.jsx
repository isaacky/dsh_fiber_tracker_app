import { useEffect, useState } from 'react';
import { api, useApi } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { ErrorBox, fmt, Loading, Modal, PageHead, Select, toast } from '../components/ui.jsx';

const ROLES = [['pm', 'Project manager'], ['supervisor', 'Site supervisor'], ['subcontractor', 'Subcontractor'], ['inspector', 'Inspector (QA)'], ['finance', 'Finance'], ['icta', 'ICTA (client)']];

function UserForm({ user: u, onClose, onSaved }) {
  const subs = useApi('/subcontractors/');
  const [f, setF] = useState(u ? { ...u, password: '' } : { username: '', first_name: '', last_name: '', email: '', phone: '', role: 'supervisor', subcontractor: '', password: '', is_active: true });
  const [err, setErr] = useState('');
  const save = async () => {
    const body = { ...f, subcontractor: f.subcontractor || null };
    if (!body.password) delete body.password;
    try { await api(u ? `/users/${u.id}/` : '/users/', { method: u ? 'PATCH' : 'POST', body }); toast('User saved'); onSaved(); } catch (e) { setErr(e.message); }
  };
  const field = (k, label, type = 'text') => <label>{label}<input type={type} value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>;
  return (
    <Modal title={u ? `Edit ${u.username}` : 'New user'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save</button></>}>
      <div className="form">
        {field('username', 'Username')}{field('first_name', 'First name')}{field('last_name', 'Last name')}
        {field('email', 'Email', 'email')}{field('phone', 'Phone')}
        <label>Role<Select value={f.role} onChange={(v) => setF({ ...f, role: v })} options={ROLES.map(([v, l]) => ({ value: v, label: l }))} /></label>
        {f.role === 'subcontractor' && <label>Subcontractor<Select value={f.subcontractor} onChange={(v) => setF({ ...f, subcontractor: v })} placeholder="Choose…" options={(subs.data || []).map((s) => ({ value: s.id, label: s.name }))} /></label>}
        {field('password', u ? 'New password (leave blank to keep)' : 'Password', 'password')}
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Active</label>
      </div>
    </Modal>
  );
}

function SubcontractorForm({ sub, onClose, onSaved }) {
  const [f, setF] = useState(sub || { name: '', contact_person: '', phone: '', email: '', kra_pin: '', daily_casual_rate: 800, daily_staff_rate: 2500, active: true });
  const [err, setErr] = useState('');
  const save = async () => {
    try { await api(sub ? `/subcontractors/${sub.id}/` : '/subcontractors/', { method: sub ? 'PATCH' : 'POST', body: f }); toast('Saved'); onSaved(); } catch (e) { setErr(e.message); }
  };
  const field = (k, label, type = 'text') => <label>{label}<input type={type} value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>;
  return (
    <Modal title={sub ? `Edit ${sub.name}` : 'New subcontractor'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save</button></>}>
      <div className="form">
        {field('name', 'Company name')}{field('contact_person', 'Contact person')}{field('phone', 'Phone')}{field('email', 'Email', 'email')}{field('kra_pin', 'KRA PIN')}
        {field('daily_casual_rate', 'Casual rate per day (KES)', 'number')}{field('daily_staff_rate', 'Staff rate per day (KES)', 'number')}
      </div>
    </Modal>
  );
}

export default function Settings() {
  const { user } = useAuth();
  const isPm = hasRole(user, 'pm');
  const settings = useApi('/settings/');
  const rates = useApi('/rate-items/');
  const users = useApi(isPm ? '/users/' : null, { page_size: 500 });
  const subs = useApi('/subcontractors/');
  const [s, setS] = useState(null);
  const [modal, setModal] = useState(null);
  useEffect(() => { if (settings.data) setS(settings.data); }, [settings.data]);

  const saveSettings = async () => {
    try { await api('/settings/', { method: 'PATCH', body: s }); toast('Settings saved'); settings.reload(); } catch (e) { toast(e.message); }
  };
  const saveRate = async (r, rate) => {
    try { await api(`/rate-items/${r.id}/`, { method: 'PATCH', body: { rate } }); toast(`${r.code} updated`); rates.reload(); } catch (e) { toast(e.message); }
  };
  const field = (k, label, type = 'text') => (
    <label>{label}<input type={type} disabled={!isPm} value={s?.[k] ?? ''} onChange={(e) => setS({ ...s, [k]: e.target.value })} /></label>
  );

  return (
    <>
      <PageHead title="Settings & users" sub="Programme targets, invoicing details, contract rate card, subcontractors and user accounts" />
      <ErrorBox error={settings.error} />
      {!s ? <Loading /> : (
        <div className="card">
          <h3>Programme & invoicing</h3>
          <div className="form" style={{ marginTop: 10 }}>
            {field('programme_km', 'Programme fibre target (km)', 'number')}{field('programme_institutions', 'Institutions target', 'number')}
            {field('vat_percent', 'VAT %', 'number')}{field('retention_percent', 'Retention %', 'number')}
            {field('invoice_prefix', 'Invoice number prefix')}{field('client_name', 'Client name')}
            {field('contractor_name', 'Our company name')}{field('contractor_kra_pin', 'Our KRA PIN')}
            <label className="full">Our address (shown on invoices)<textarea disabled={!isPm} value={s.contractor_address || ''} onChange={(e) => setS({ ...s, contractor_address: e.target.value })} /></label>
          </div>
          {isPm && <div className="row" style={{ marginTop: 12 }}><button className="btn pri" onClick={saveSettings}>Save settings</button><span className="muted small">Next invoice number: {s.invoice_prefix}-{new Date().getFullYear()}-{String(s.next_invoice_seq).padStart(4, '0')}</span></div>}
        </div>
      )}

      <div className="card" style={{ marginTop: 14 }}>
        <h3>Contract rate card (KES, excl. VAT)</h3><div className="hint">Used to price invoices. Changes apply to invoices generated afterwards.</div>
        {!rates.data ? <Loading /> : (
          <table><thead><tr><th>Code</th><th>Description</th><th>Unit</th><th className="r">Rate</th></tr></thead>
            <tbody>{rates.data.map((r) => (
              <tr key={r.id}><td className="mono small">{r.code}</td><td>{r.description}</td><td>{r.unit}</td>
                <td className="r"><input type="number" defaultValue={r.rate} style={{ width: 140, textAlign: 'right' }} onBlur={(e) => Number(e.target.value) !== Number(r.rate) && saveRate(r, e.target.value)} /></td></tr>
            ))}</tbody></table>
        )}
      </div>

      <div className="card" style={{ marginTop: 14 }}>
        <div className="row"><h3>Subcontractors</h3><span className="spacer" />{isPm && <button className="btn sm" onClick={() => setModal({ sub: null })}>+ Add</button>}</div>
        {!subs.data ? <Loading /> : (
          <table style={{ marginTop: 8 }}><thead><tr><th>Name</th><th>Contact</th><th>Phone</th><th className="r">Casual / day</th><th className="r">Staff / day</th><th /></tr></thead>
            <tbody>{subs.data.map((x) => (
              <tr key={x.id}><td>{x.name}</td><td>{x.contact_person}</td><td className="mono small">{x.phone}</td>
                <td className="r num">{fmt(x.daily_casual_rate)}</td><td className="r num">{fmt(x.daily_staff_rate)}</td>
                <td>{isPm && <button className="btn sm" onClick={() => setModal({ sub: x })}>Edit</button>}</td></tr>
            ))}</tbody></table>
        )}
      </div>

      {isPm && (
        <div className="card" style={{ marginTop: 14 }}>
          <div className="row"><h3>Users</h3><span className="spacer" /><button className="btn sm" onClick={() => setModal({ user: null })}>+ Add user</button></div>
          {!users.data ? <Loading /> : (
            <table style={{ marginTop: 8 }}><thead><tr><th>Username</th><th>Name</th><th>Role</th><th>Subcontractor</th><th>Active</th><th /></tr></thead>
              <tbody>{users.data.results.map((u) => (
                <tr key={u.id}><td className="mono small">{u.username}</td><td>{u.full_name}</td><td>{u.role_label}</td><td>{u.subcontractor_name || '—'}</td>
                  <td>{u.is_active ? 'Yes' : 'No'}</td><td><button className="btn sm" onClick={() => setModal({ user: u })}>Edit</button></td></tr>
              ))}</tbody></table>
          )}
          <p className="muted small">Hub supervisors are assigned on each hub. Checklists can be edited in the <a href="/admin/quality/checklisttemplate/" target="_blank" rel="noreferrer">admin site</a>.</p>
        </div>
      )}

      {modal && 'user' in modal && <UserForm user={modal.user} onClose={() => setModal(null)} onSaved={() => { setModal(null); users.reload(); }} />}
      {modal && 'sub' in modal && <SubcontractorForm sub={modal.sub} onClose={() => setModal(null)} onSaved={() => { setModal(null); subs.reload(); }} />}
    </>
  );
}
