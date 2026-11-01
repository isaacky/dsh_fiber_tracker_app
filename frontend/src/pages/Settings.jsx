import { useEffect, useState } from 'react';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { confirmDialog, ErrorBox, fmt, Loading, Modal, notifyError, PageHead, Pager, Select, toast, useClientPage } from '../components/ui.jsx';

const ROLES = [['pm', 'Project manager'], ['supervisor', 'Site supervisor'], ['subcontractor', 'Subcontractor'], ['inspector', 'Inspector (QA)'], ['finance', 'Finance'], ['icta', 'ICTA (client)'], ['noc', 'NOC / helpdesk'], ['technician', 'Maintenance technician']];

function UserForm({ user: u, onClose, onSaved }) {
  const subs = useApi('/subcontractors/');
  const [f, setF] = useState(u ? { ...u, password: '' } : { username: '', first_name: '', last_name: '', email: '', phone: '', role: 'supervisor', subcontractor: '', password: '', is_active: true });
  const [err, setErr] = useState('');
  const save = async () => {
    const body = { ...f, subcontractor: f.subcontractor || null };
    if (!body.password) delete body.password;
    try { await api(u ? `/users/${u.id}/` : '/users/', { method: u ? 'PATCH' : 'POST', body }); toast(u ? `User ${f.username} updated` : `User ${f.username} created`); onSaved(); } catch (e) { setErr(e.message); notifyError(e); }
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
  const [f, setF] = useState(sub || { name: '', contact_person: '', phone: '', email: '', kra_pin: '', daily_casual_rate: 800, daily_skilled_casual_rate: 1200, daily_staff_rate: 2500, active: true });
  const [err, setErr] = useState('');
  const save = async () => {
    try { await api(sub ? `/subcontractors/${sub.id}/` : '/subcontractors/', { method: sub ? 'PATCH' : 'POST', body: f }); toast(`${f.name} saved`); onSaved(); } catch (e) { setErr(e.message); notifyError(e); }
  };
  const field = (k, label, type = 'text') => <label>{label}<input type={type} value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>;
  return (
    <Modal title={sub ? `Edit ${sub.name}` : 'New subcontractor'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save</button></>}>
      <div className="form">
        {field('name', 'Company name')}{field('contact_person', 'Contact person')}{field('phone', 'Phone')}{field('email', 'Email', 'email')}{field('kra_pin', 'KRA PIN')}
        {field('daily_skilled_casual_rate', 'Skilled casual rate per day (KES)', 'number')}{field('daily_casual_rate', 'Unskilled casual rate per day (KES)', 'number')}{field('daily_staff_rate', 'Staff rate per day (KES)', 'number')}
      </div>
    </Modal>
  );
}

function RegionRow({ r, canEdit, onChanged }) {
  const [f, setF] = useState({ name: r.name, target_km: r.target_km ?? '', target_institutions: r.target_institutions ?? '' });
  const dirty = f.name !== r.name || String(f.target_km) !== String(r.target_km ?? '') || String(f.target_institutions) !== String(r.target_institutions ?? '');
  const save = async () => {
    try {
      await api(`/regions/${r.id}/`, { method: 'PATCH', body: { name: f.name, target_km: f.target_km === '' ? null : f.target_km, target_institutions: f.target_institutions === '' ? null : f.target_institutions } });
      toast(`${f.name} saved`); onChanged();
    } catch (e) { notifyError(e); }
  };
  const remove = async () => {
    if (!(await confirmDialog({ title: `Delete region ${r.name}?`, message: 'Only regions with no hubs can be deleted.', confirmText: 'Delete', danger: true }))) return;
    try { await api(`/regions/${r.id}/`, { method: 'DELETE' }); toast(`${r.name} deleted`, 'info'); onChanged(); } catch (e) { notifyError(e); }
  };
  return (
    <tr>
      <td>{canEdit ? <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} style={{ width: '100%' }} /> : r.name}</td>
      <td className="r num">{r.hubs}</td>
      <td className="r">
        {canEdit ? <input type="number" min="0" step="0.1" value={f.target_km} placeholder={`${fmt(r.hubs_planned_km, 1)} (from hubs)`} onChange={(e) => setF({ ...f, target_km: e.target.value })} style={{ width: 150, textAlign: 'right' }} /> : <span className="num">{fmt(r.effective_target_km, 1)}</span>}
        <div className="muted small">{r.target_km === null ? 'using sum of hubs' : `hubs total ${fmt(r.hubs_planned_km, 1)}`}</div>
      </td>
      <td className="r">
        {canEdit ? <input type="number" min="0" value={f.target_institutions} placeholder={`${fmt(r.hubs_institutions)} (from hubs)`} onChange={(e) => setF({ ...f, target_institutions: e.target.value })} style={{ width: 130, textAlign: 'right' }} /> : <span className="num">{fmt(r.effective_target_institutions)}</span>}
        <div className="muted small">{r.target_institutions === null ? 'using hubs' : `on hubs ${fmt(r.hubs_institutions)}`}</div>
      </td>
      {canEdit && <td style={{ whiteSpace: 'nowrap' }}><button className="btn sm pri" disabled={!dirty} onClick={save}>Save</button>{' '}<button className="btn sm danger" onClick={remove} disabled={r.hubs > 0} title={r.hubs > 0 ? 'Move its hubs first' : 'Delete'}>Delete</button></td>}
    </tr>
  );
}

function Regions({ canEdit }) {
  const [kind, setKind] = useState('admin');
  const regions = useApi('/regions/', { kind });
  const [name, setName] = useState('');
  const add = async () => {
    if (!name.trim()) return;
    try { await api('/regions/', { method: 'POST', body: { kind, name: name.trim() } }); toast(`Region ${name.trim()} added`); setName(''); regions.reload(); } catch (e) { notifyError(e); }
  };
  const rows = regions.data || [];
  return (
    <div className="card" style={{ marginTop: 14 }}>
      <div className="row">
        <div><h3>Regions & targets</h3><div className="hint">Each hub has an ICTA administrative region and a KPLC region. Leave a target blank to use the total of the region's hubs.</div></div>
        <span className="spacer" />
        <div className="seg">
          <button className={kind === 'admin' ? 'on' : ''} onClick={() => setKind('admin')}>ICTA administrative</button>
          <button className={kind === 'kplc' ? 'on' : ''} onClick={() => setKind('kplc')}>KPLC</button>
        </div>
      </div>
      {!regions.data ? <Loading /> : (
        <table style={{ marginTop: 8 }}>
          <thead><tr><th>Region</th><th className="r">Hubs</th><th className="r">Target km</th><th className="r">Target institutions</th>{canEdit && <th />}</tr></thead>
          <tbody>
            {rows.map((r) => <RegionRow key={`${r.id}-${r.target_km}-${r.target_institutions}-${r.name}`} r={r} canEdit={canEdit} onChanged={regions.reload} />)}
            <tr><td><b>Total</b></td><td className="r num"><b>{fmt(rows.reduce((a, r) => a + r.hubs, 0))}</b></td>
              <td className="r num"><b>{fmt(rows.reduce((a, r) => a + r.effective_target_km, 0), 1)}</b></td>
              <td className="r num"><b>{fmt(rows.reduce((a, r) => a + r.effective_target_institutions, 0))}</b></td>{canEdit && <td />}</tr>
          </tbody>
        </table>
      )}
      {canEdit && (
        <div className="row" style={{ marginTop: 10 }}>
          <input placeholder={`New ${kind === 'admin' ? 'ICTA administrative' : 'KPLC'} region name`} value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && add()} style={{ width: 280 }} />
          <button className="btn" onClick={add} disabled={!name.trim()}>+ Add region</button>
        </div>
      )}
    </div>
  );
}

function SlaTargets({ canEdit }) {
  const sla = useApi('/maintenance/sla/');
  const save = async (r, field, hours) => {
    const minutes = Math.round(Number(hours) * 60);
    if (!minutes || minutes === r[field]) return;
    try { await api(`/maintenance/sla/${r.id}/`, { method: 'PATCH', body: { [field]: minutes } }); toast(`${r.priority.toUpperCase()} target updated`); sla.reload(); } catch (e) { notifyError(e); }
  };
  if (sla.error?.status === 403) return null;
  return (
    <div className="card" style={{ marginTop: 14 }}>
      <h3>Maintenance targets (SLA)</h3>
      <div className="hint">Hours from when a fault is reported. Response = technician on site; restoration = service restored. Applies to tickets raised after a change.</div>
      {!sla.data ? <Loading /> : (
        <table><thead><tr><th>Priority</th><th className="r">Response (hours)</th><th className="r">Restoration (hours)</th></tr></thead>
          <tbody>{sla.data.map((r) => (
            <tr key={`${r.id}-${r.response_minutes}-${r.restore_minutes}`}><td>{r.priority_label}<div className="muted small">{r.notes}</div></td>
              {['response_minutes', 'restore_minutes'].map((f) => (
                <td key={f} className="r">{canEdit
                  ? <input type="number" min="0.25" step="0.25" defaultValue={r[f] / 60} style={{ width: 110, textAlign: 'right' }} onBlur={(e) => save(r, f, e.target.value)} />
                  : <span className="num">{fmt(r[f] / 60, 1)}</span>}</td>
              ))}</tr>
          ))}</tbody></table>
      )}
    </div>
  );
}

function Logo({ s, canEdit, onChange }) {
  const [busy, setBusy] = useState(false);
  const upload = async (file) => {
    if (!file) return;
    if (!['image/png', 'image/jpeg'].includes(file.type)) { toast('The logo must be a PNG or JPEG image', 'warn'); return; }
    const fd = new FormData();
    fd.append('file', file);
    setBusy(true);
    try { onChange(await api('/settings/logo/', { method: 'POST', body: fd })); toast('Logo saved — it now appears on invoices and certificates'); } catch (e) { notifyError(e); }
    setBusy(false);
  };
  const remove = async () => {
    if (!(await confirmDialog({ title: 'Remove logo?', message: 'Invoices and certificates will show the company name only.', confirmText: 'Remove', danger: true }))) return;
    try { onChange(await api('/settings/logo/', { method: 'DELETE' })); toast('Logo removed', 'info'); } catch (e) { notifyError(e); }
  };
  return (
    <div className="row" style={{ alignItems: 'center', gap: 12 }}>
      <span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Logo</span>
      {s.logo_url ? <img src={s.logo_url} alt="Company logo" style={{ maxHeight: 48, maxWidth: 160, objectFit: 'contain', background: '#fff', borderRadius: 4, padding: 4, border: '1px solid var(--line)' }} />
        : <span className="muted small">No logo — the company name is used</span>}
      {canEdit && <label className="btn sm" style={{ cursor: 'pointer' }}>{busy ? 'Uploading…' : s.logo_url ? 'Replace' : 'Upload PNG / JPEG'}
        <input type="file" accept="image/png,image/jpeg" hidden onChange={(e) => { upload(e.target.files[0]); e.target.value = ''; }} /></label>}
      {canEdit && s.logo_url && <button className="btn sm" onClick={remove}>Remove</button>}
    </div>
  );
}

export default function Settings() {
  const { user } = useAuth();
  const isPm = hasRole(user, 'pm');
  const settings = useApi('/settings/');
  const rates = useApi('/rate-items/');
  const users = usePaged(isPm ? '/users/' : null, {}, 25);
  const subs = useApi('/subcontractors/');
  const [s, setS] = useState(null);
  const [modal, setModal] = useState(null);
  const subPage = useClientPage(subs.data, 25);
  const sendReset = async (u) => {
    if (!u.email) { toast(`${u.username} has no email address — edit the user and add one first`, 'warn'); return; }
    if (!(await confirmDialog({ title: 'Send password reset link?', message: `An email with a one-time link will go to ${u.email}.`, confirmText: 'Send link' }))) return;
    try { const r = await api(`/users/${u.id}/send_reset/`, { method: 'POST' }); toast(r.detail); } catch (e) { notifyError(e); }
  };
  useEffect(() => { if (settings.data) setS(settings.data); }, [settings.data]);

  const saveSettings = async () => {
    try { await api('/settings/', { method: 'PATCH', body: s }); toast('Settings saved'); settings.reload(); } catch (e) { notifyError(e); }
  };
  const saveRate = async (r, rate) => {
    try { await api(`/rate-items/${r.id}/`, { method: 'PATCH', body: { rate } }); toast(`${r.code} rate set to KES ${fmt(rate)}`); rates.reload(); } catch (e) { notifyError(e); }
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
            {field('payment_terms_days', 'Payment terms (days, 0 = no due date)', 'number')}
            {field('programme_name', 'Programme name (on invoices)')}
          </div>
          <h3 style={{ marginTop: 18 }}>Our company (letterhead on invoices and certificates)</h3>
          <div className="form" style={{ marginTop: 10 }}>
            {field('contractor_name', 'Company name')}{field('contractor_kra_pin', 'KRA PIN')}
            {field('contractor_phone', 'Phone')}{field('contractor_email', 'Email', 'email')}
            <label className="full">Address<textarea disabled={!isPm} value={s.contractor_address || ''} onChange={(e) => setS({ ...s, contractor_address: e.target.value })} /></label>
            <div className="full"><Logo s={s} canEdit={isPm} onChange={(next) => { setS((x) => ({ ...x, logo_url: next.logo_url })); }} /></div>
          </div>
          <h3 style={{ marginTop: 18 }}>Bank details (printed on invoices)</h3>
          <div className="form" style={{ marginTop: 10 }}>
            {field('bank_name', 'Bank')}{field('bank_branch', 'Branch')}
            {field('bank_account_name', 'Account name')}{field('bank_account_number', 'Account number')}
            {field('bank_swift', 'SWIFT / bank code')}
          </div>
          <h3 style={{ marginTop: 18 }}>Client (bill to)</h3>
          <div className="form" style={{ marginTop: 10 }}>
            {field('client_kra_pin', 'Client KRA PIN')}
            <label className="full">Client address<textarea disabled={!isPm} value={s.client_address || ''} onChange={(e) => setS({ ...s, client_address: e.target.value })} /></label>
          </div>
          {isPm && <div className="row" style={{ marginTop: 12 }}><button className="btn pri" onClick={saveSettings}>Save settings</button><span className="muted small">Next invoice number: {s.invoice_prefix}-{new Date().getFullYear()}-{String(s.next_invoice_seq).padStart(4, '0')}</span></div>}
        </div>
      )}

      <Regions canEdit={isPm} />

      <SlaTargets canEdit={isPm} />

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
          <table style={{ marginTop: 8 }}><thead><tr><th>Name</th><th>Contact</th><th>Phone</th><th className="r">Skilled casual / day</th><th className="r">Unskilled casual / day</th><th className="r">Staff / day</th><th /></tr></thead>
            <tbody>{subPage.rows.map((x) => (
              <tr key={x.id}><td>{x.name}</td><td>{x.contact_person}</td><td className="mono small">{x.phone}</td>
                <td className="r num">{fmt(x.daily_skilled_casual_rate)}</td><td className="r num">{fmt(x.daily_casual_rate)}</td><td className="r num">{fmt(x.daily_staff_rate)}</td>
                <td>{isPm && <button className="btn sm" onClick={() => setModal({ sub: x })}>Edit</button>}</td></tr>
            ))}</tbody></table>
        )}
        <Pager {...subPage.pager} />
      </div>

      {isPm && (
        <div className="card" style={{ marginTop: 14 }}>
          <div className="row"><h3>Users</h3><span className="spacer" /><button className="btn sm" onClick={() => setModal({ user: null })}>+ Add user</button></div>
          {!users.data ? <Loading /> : (
            <table style={{ marginTop: 8 }}><thead><tr><th>Username</th><th>Name</th><th>Role</th><th>Subcontractor</th><th>Active</th><th /></tr></thead>
              <tbody>{users.rows.map((u) => (
                <tr key={u.id}><td className="mono small">{u.username}</td><td>{u.full_name}<div className="muted small">{u.email}</div></td><td>{u.role_label}</td><td>{u.subcontractor_name || '—'}</td>
                  <td>{u.is_active ? 'Yes' : 'No'}</td>
                  <td style={{ whiteSpace: 'nowrap' }}><button className="btn sm" onClick={() => setModal({ user: u })}>Edit</button>{' '}<button className="btn sm" onClick={() => sendReset(u)}>Send reset link</button></td></tr>
              ))}</tbody></table>
          )}
          <Pager {...users.pager} />
          <p className="muted small">Hub supervisors are assigned on each hub. Checklists can be edited in the <a href="/admin/quality/checklisttemplate/" target="_blank" rel="noreferrer">admin site</a>.</p>
        </div>
      )}

      {modal && 'user' in modal && <UserForm user={modal.user} onClose={() => setModal(null)} onSaved={() => { setModal(null); users.reload(); }} />}
      {modal && 'sub' in modal && <SubcontractorForm sub={modal.sub} onClose={() => setModal(null)} onSaved={() => { setModal(null); subs.reload(); }} />}
    </>
  );
}
