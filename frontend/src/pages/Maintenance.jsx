import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import Attachments from '../components/Attachments.jsx';
import {
  ask, confirmDialog, dateTime, Empty, ErrorBox, fmt, Loading, Modal, money, notifyError, PageHead, Pager,
  SearchSelect, Select, toast,
} from '../components/ui.jsx';
import { useRegions } from './Hubs.jsx';
import { useHubOptions } from './Logs.jsx';

const ADMIN = ['pm', 'noc'];
const PRIORITY_CLASS = { p1: 'crit', p2: 'serious', p3: 'warn', p4: 'info' };
const STATUS_CLASS = { open: 'crit', assigned: 'warn', en_route: 'info', on_site: 'info', resolved: 'good', closed: 'good', cancelled: '' };

export function duration(min) {
  if (min === null || min === undefined) return '—';
  const m = Math.abs(Math.round(min));
  if (m < 60) return `${m} min`;
  if (m < 60 * 48) return `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`;
  return `${fmt(m / 1440, 1)} days`;
}

/** Countdown or result for one SLA target. */
export function SlaCell({ due, doneAt, label }) {
  if (!due) return <span className="muted small">—</span>;
  const dueT = new Date(due).getTime();
  if (doneAt) {
    const late = new Date(doneAt).getTime() > dueT;
    return <span className={`pill ${late ? 'crit' : 'good'}`} title={`${label} target ${dateTime(due)}`}>{late ? `Missed by ${duration((new Date(doneAt).getTime() - dueT) / 60000)}` : 'Met'}</span>;
  }
  const left = (dueT - Date.now()) / 60000;
  if (left < 0) return <span className="pill crit" title={`${label} target ${dateTime(due)}`}>Overdue {duration(left)}</span>;
  return <span className={`pill ${left < 60 ? 'warn' : 'info'}`} title={`${label} target ${dateTime(due)}`}>{duration(left)} left</span>;
}

export function PriorityPill({ p, label }) {
  return <span className={`pill ${PRIORITY_CLASS[p] || ''}`} title={label}>{(p || '').toUpperCase()}</span>;
}

export function useMaintChoices() {
  const c = useApi('/maintenance/choices/');
  return c.data || { priorities: [], categories: [], root_causes: [], statuses: [], sources: [], assignees: [] };
}

const nowLocal = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };

/* ------------------------------------------------------------------ new ticket */
function TicketForm({ onClose, onSaved, presetHub }) {
  const choices = useMaintChoices();
  const hubOptions = useHubOptions();
  const [f, setF] = useState({ hub: presetHub || '', institution: '', equipment: '', title: '', description: '', category: 'fibre_cut', priority: 'p3', source: 'monitoring', reported_by_name: '', reported_at: nowLocal(), assigned_to: '' });
  const insts = useApi(f.hub ? '/institutions/' : null, { hub: f.hub, page_size: 2000 });
  const eq = useApi(f.hub ? '/equipment/' : null, { hub: f.hub, page_size: 2000 });
  const instOptions = useMemo(() => (insts.data?.results || []).map((i) => ({ value: i.id, label: i.name })), [insts.data]);
  const eqOptions = useMemo(() => (eq.data?.results || []).filter((e) => !f.institution || !e.institution || String(e.institution) === String(f.institution))
    .map((e) => ({ value: e.id, label: `${e.type_label} ${e.serial}`, sub: e.institution_name || 'hub site' })), [eq.data, f.institution]);
  const [err, setErr] = useState('');
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v?.target ? v.target.value : v }));
  const save = async () => {
    setErr('');
    try {
      const t = await api('/maintenance/tickets/', {
        method: 'POST',
        body: { ...f, institution: f.institution || null, equipment: f.equipment || null, assigned_to: f.assigned_to || null, reported_at: new Date(f.reported_at).toISOString() },
      });
      toast(`Ticket ${t.number} raised${t.assigned_to_name ? ` and assigned to ${t.assigned_to_name}` : ''}`);
      onSaved(t);
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  const pr = choices.priorities.find((p) => p.value === f.priority);
  return (
    <Modal title="Raise maintenance ticket" onClose={onClose} wide
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Raise ticket</button></>}>
      <div className="form">
        <label className="full">Hub<SearchSelect value={f.hub} onChange={(v) => setF({ ...f, hub: v, institution: '', equipment: '' })} options={hubOptions} placeholder="Type hub name, code or county…" /></label>
        <label>Institution affected (optional)<SearchSelect value={f.institution} onChange={set('institution')} options={instOptions} placeholder={f.hub ? 'Whole hub / route' : 'Choose hub first'} disabled={!f.hub} /></label>
        <label>Equipment (optional)<SearchSelect value={f.equipment} onChange={set('equipment')} options={eqOptions} placeholder={f.hub ? 'Type serial…' : 'Choose hub first'} disabled={!f.hub} /></label>
        <label className="full">Title<input value={f.title} onChange={set('title')} placeholder="e.g. Backbone cut near Ahero — hub isolated" /></label>
        <label>Category<Select value={f.category} onChange={set('category')} options={choices.categories} /></label>
        <label>Priority<Select value={f.priority} onChange={set('priority')} options={choices.priorities} /></label>
        <label>Source<Select value={f.source} onChange={set('source')} options={choices.sources} /></label>
        <label>Reported at<input type="datetime-local" value={f.reported_at} max={nowLocal()} onChange={set('reported_at')} /></label>
        <label>Caller / reporter<input value={f.reported_by_name} onChange={set('reported_by_name')} placeholder="Name and phone" /></label>
        <label>Assign to (optional)<Select value={f.assigned_to} onChange={set('assigned_to')} placeholder="Assign later" options={choices.assignees.map((a) => ({ value: a.value, label: `${a.label} (${a.role})` }))} /></label>
        <label className="full">Description<textarea value={f.description} onChange={set('description')} /></label>
      </div>
      {pr && <p className="muted small">{pr.label}. Response and restoration targets come from the SLA table in Settings and are counted from the reported time.</p>}
    </Modal>
  );
}

/* ------------------------------------------------------------------ ticket detail */
export function TicketDetail({ id, onClose, onChanged }) {
  const { user } = useAuth();
  const t = useApi(`/maintenance/tickets/${id}/`);
  const choices = useMaintChoices();
  const mats = useApi('/materials/', { active: true });
  const [panel, setPanel] = useState(null);
  const [form, setForm] = useState({});
  const d = t.data;
  const isAdmin = hasRole(user, ...ADMIN);
  const isMine = d?.assigned_to === user.id;
  const canField = isAdmin || isMine;
  const eq = useApi(panel === 'swap' && d ? '/equipment/' : null, { hub: d?.hub, page_size: 2000 });
  const done = () => { t.reload(); onChanged?.(); setPanel(null); setForm({}); };

  const post = async (path, body, msg, type = 'success') => {
    try { await api(`/maintenance/tickets/${id}/${path}/`, { method: 'POST', body }); toast(msg, type); done(); return true; } catch (e) { notifyError(e); return false; }
  };
  const move = (to, extra = {}, msg) => post('move', { to, ...extra }, msg);
  const reopen = async () => { const note = await ask({ title: 'Re-open ticket', label: 'Why is service not restored?', required: true, multiline: true, confirmText: 'Re-open' }); if (note) move('assigned', { note }, 'Ticket re-opened'); };
  const cancel = async () => { const note = await ask({ title: 'Cancel ticket', label: 'Reason', required: true, confirmText: 'Cancel ticket', danger: true }); if (note) move('cancelled', { note }, 'Ticket cancelled', 'warn'); };
  const close = async () => { if (await confirmDialog({ title: 'Close ticket?', message: 'Confirm with the institution/NOC that service is stable before closing.', confirmText: 'Close ticket' })) move('closed', {}, 'Ticket closed'); };
  const note = async () => { const n = await ask({ title: 'Add note', label: 'Note', required: true, multiline: true, confirmText: 'Add note' }); if (n) post('note', { note: n }, 'Note added', 'info'); };
  const matOptions = useMemo(() => (mats.data || []).map((m) => ({ value: m.id, label: m.name, sub: `${m.code} · ${m.unit}` })), [mats.data]);
  const eqOptions = useMemo(() => (eq.data?.results || []).filter((e) => !['faulty', 'rma'].includes(e.status)).map((e) => ({ value: e.id, label: `${e.type_label} ${e.serial}`, sub: e.institution_name || 'hub site' })), [eq.data]);

  const active = d && ['open', 'assigned', 'en_route', 'on_site'].includes(d.status);
  return (
    <Modal title={d ? `${d.number} — ${d.title}` : 'Ticket'} onClose={onClose} wide
      actions={d && <>
        <span style={{ marginRight: 'auto' }} />
        {active && canField && <button className="btn" onClick={note}>Add note</button>}
        {isAdmin && active && <button className="btn" onClick={() => setPanel('assign')}>{d.assigned_to ? 'Re-assign' : 'Assign'}</button>}
        {canField && d.status === 'assigned' && <button className="btn" onClick={() => move('en_route', {}, 'Marked en route')}>En route</button>}
        {canField && ['assigned', 'en_route'].includes(d.status) && <button className="btn" onClick={() => move('on_site', {}, 'Marked on site — response time recorded')}>Arrived on site</button>}
        {canField && ['assigned', 'en_route', 'on_site'].includes(d.status) && <button className="btn pri" onClick={() => setPanel('resolve')}>Service restored</button>}
        {isAdmin && d.status === 'resolved' && <><button className="btn" onClick={reopen}>Re-open</button><button className="btn pri" onClick={close}>Close ticket</button></>}
        {isAdmin && active && <button className="btn danger" onClick={cancel}>Cancel</button>}
        <button className="btn" onClick={onClose}>Close</button>
      </>}>
      {!d ? <Loading /> : (
        <>
          <div className="row" style={{ marginBottom: 10 }}>
            <PriorityPill p={d.priority} label={d.priority_label} /><span className="small">{d.priority_label}</span>
            <span className={`pill ${STATUS_CLASS[d.status]}`}>{d.status_label}</span>
            <span className="muted small">· {d.category_label} · {d.source_label}</span>
          </div>
          <div className="detail-grid">
            <div><div className="k">Hub</div><div className="v"><Link to={`/hubs/${d.hub}`} onClick={onClose}>{d.hub_name}</Link> <span className="mono muted small">{d.hub_code}</span><div className="muted small">{d.county} · {d.admin_region_name || '—'} / KPLC {d.kplc_region_name || '—'}</div></div></div>
            <div><div className="k">Institution</div><div className="v">{d.institution_name || '—'}</div></div>
            <div><div className="k">Equipment</div><div className="v">{d.equipment_label || '—'}</div></div>
            <div><div className="k">Reported</div><div className="v">{dateTime(d.reported_at)}<div className="muted small">{d.reported_by_name}</div></div></div>
            <div><div className="k">Assigned to</div><div className="v">{d.assigned_to_name || <span className="pill crit">Unassigned</span>}</div></div>
            <div><div className="k">Response (on site)</div><div className="v"><SlaCell due={d.response_due} doneAt={d.arrived_at || d.resolved_at} label="Response" /><div className="muted small">{d.minutes_to_respond !== null ? `took ${duration(d.minutes_to_respond)}` : `due ${dateTime(d.response_due)}`}</div></div></div>
            <div><div className="k">Restoration</div><div className="v"><SlaCell due={d.restore_due} doneAt={d.resolved_at} label="Restoration" /><div className="muted small">{d.minutes_to_restore !== null ? `took ${duration(d.minutes_to_restore)}` : `due ${dateTime(d.restore_due)}`}</div></div></div>
            {d.root_cause && <div><div className="k">Root cause</div><div className="v">{d.root_cause_label}</div></div>}
          </div>
          {d.description && <div className="banner" style={{ whiteSpace: 'pre-line' }}>{d.description}</div>}
          {d.resolution && <div className="banner"><b>Resolution:</b> {d.resolution}</div>}

          {panel === 'assign' && (
            <div className="card" style={{ marginBottom: 12 }}>
              <div className="row">
                <Select value={form.assigned_to || ''} onChange={(v) => setForm({ assigned_to: v })} placeholder="Choose technician…" options={choices.assignees.map((a) => ({ value: a.value, label: `${a.label} (${a.role})` }))} />
                <button className="btn pri" disabled={!form.assigned_to} onClick={() => post('assign', { assigned_to: form.assigned_to }, 'Ticket assigned')}>Assign</button>
                <button className="btn" onClick={() => setPanel(null)}>Cancel</button>
              </div>
            </div>
          )}
          {panel === 'resolve' && (
            <div className="card" style={{ marginBottom: 12 }}>
              <h3>Service restored</h3>
              <div className="form" style={{ marginTop: 8 }}>
                <label>Root cause<Select value={form.root_cause || ''} onChange={(v) => setForm({ ...form, root_cause: v })} placeholder="Choose…" options={choices.root_causes} /></label>
                <label className="full">What was done<textarea value={form.resolution || ''} onChange={(e) => setForm({ ...form, resolution: e.target.value })} /></label>
              </div>
              <div className="row" style={{ marginTop: 8 }}>
                <button className="btn pri" disabled={!form.root_cause || !form.resolution} onClick={() => move('resolved', form, 'Service restored — restoration time recorded')}>Confirm restored</button>
                <button className="btn" onClick={() => setPanel(null)}>Cancel</button>
              </div>
            </div>
          )}

          <div className="grid cols2" style={{ gap: 12 }}>
            <div>
              <div className="row"><h3 style={{ fontSize: 14, margin: 0 }}>Materials used</h3><span className="spacer" />{canField && active && <button className="btn sm" onClick={() => setPanel(panel === 'mat' ? null : 'mat')}>+ Add</button>}</div>
              {panel === 'mat' && (
                <div className="row" style={{ margin: '8px 0', flexWrap: 'nowrap' }}>
                  <SearchSelect style={{ flex: 3 }} value={form.material} onChange={(v) => setForm({ ...form, material: v })} options={matOptions} placeholder="Material…" />
                  <input type="number" min="0" style={{ flex: 1, width: 90 }} placeholder="Qty" value={form.quantity || ''} onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
                  <button className="btn sm pri" disabled={!form.material || !form.quantity} onClick={() => post('materials', { material: form.material, quantity: form.quantity }, 'Material added')}>Add</button>
                </div>
              )}
              {d.materials.length === 0 ? <div className="muted small" style={{ marginTop: 6 }}>None recorded.</div> : (
                <table style={{ marginTop: 6 }}><tbody>{d.materials.map((m) => (
                  <tr key={m.id}><td>{m.material_name}</td><td className="r num">{fmt(m.quantity, 2)} {m.unit}</td>{m.cost !== undefined && <td className="r num">{money(m.cost)}</td>}</tr>
                ))}</tbody></table>
              )}
            </div>
            <div>
              <div className="row"><h3 style={{ fontSize: 14, margin: 0 }}>Equipment swaps</h3><span className="spacer" />{canField && active && <button className="btn sm" onClick={() => setPanel(panel === 'swap' ? null : 'swap')}>+ Swap unit</button>}</div>
              {panel === 'swap' && (
                <div className="form" style={{ margin: '8px 0' }}>
                  <label className="full">Faulty unit removed<SearchSelect value={form.removed} onChange={(v) => setForm({ ...form, removed: v })} options={eqOptions} placeholder="Type serial…" /></label>
                  <label>New unit serial<input value={form.new_serial || ''} onChange={(e) => setForm({ ...form, new_serial: e.target.value })} /></label>
                  <label>Model (if new)<input value={form.new_model || ''} onChange={(e) => setForm({ ...form, new_model: e.target.value })} /></label>
                  <div className="full row"><button className="btn sm pri" disabled={!form.removed || !form.new_serial} onClick={() => post('swap', form, 'Equipment swapped — removed unit marked faulty')}>Record swap</button></div>
                </div>
              )}
              {d.swaps.length === 0 ? <div className="muted small" style={{ marginTop: 6 }}>None.</div> : (
                <table style={{ marginTop: 6 }}><tbody>{d.swaps.map((s) => (
                  <tr key={s.id}><td>{s.type_label}</td><td className="mono small">{s.removed_serial} → {s.installed_serial}</td><td className="small muted">{dateTime(s.at)}</td></tr>
                ))}</tbody></table>
              )}
            </div>
          </div>

          <h3 style={{ fontSize: 14, margin: '16px 0 6px' }}>Timeline</h3>
          <table><tbody>{d.events.map((e) => (
            <tr key={e.id}>
              <td className="small num" style={{ whiteSpace: 'nowrap' }}>{dateTime(e.at)}</td>
              <td>{e.status && <span className={`pill ${STATUS_CLASS[e.status]}`}>{e.status_label}</span>} {e.note}</td>
              <td className="small muted">{e.by_name}{e.latitude ? <> · <a href={`https://www.openstreetmap.org/?mlat=${e.latitude}&mlon=${e.longitude}#map=15/${e.latitude}/${e.longitude}`} target="_blank" rel="noreferrer">GPS</a></> : null}</td>
            </tr>
          ))}</tbody></table>

          <Attachments type="ticket" id={d.id} canUpload={canField} />
        </>
      )}
    </Modal>
  );
}

/* ------------------------------------------------------------------ page */
export default function Maintenance() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const p = Object.fromEntries(params.entries());
  const setP = (k, v) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); setParams(n, { replace: true }); };
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState(p.ticket ? Number(p.ticket) : null);
  const choices = useMaintChoices();
  const regions = useRegions('admin');
  const isAdmin = hasRole(user, ...ADMIN);
  const view = p.view || 'active';
  const filters = {
    active: view === 'active' ? 'true' : '', status: view === 'closed' ? 'resolved,closed,cancelled' : '', breached: p.breached,
    priority: p.priority, admin_region: p.admin_region, assigned_to: p.assigned_to, search: p.search, ordering: view === 'active' ? 'restore_due' : '-reported_at',
  };
  const tickets = usePaged('/maintenance/tickets/', filters, 25);
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 60000); return () => clearInterval(t); }, []); // refresh countdowns

  return (
    <>
      <PageHead title="Maintenance tickets" sub={isAdmin ? 'Faults raised by the NOC/helpdesk, with response and restoration targets' : 'Tickets assigned to you'}>
        {isAdmin && <button className="btn pri" onClick={() => setCreating(true)}>+ Raise ticket</button>}
      </PageHead>
      <div className="filters">
        <div className="seg">
          {[['active', 'Open'], ['closed', 'Restored / closed'], ['all', 'All']].map(([k, l]) => <button key={k} className={view === k ? 'on' : ''} onClick={() => setP('view', k === 'active' ? '' : k)}>{l}</button>)}
        </div>
        <Select value={p.priority} onChange={(v) => setP('priority', v)} placeholder="All priorities" options={choices.priorities} />
        <Select value={p.admin_region} onChange={(v) => setP('admin_region', v)} placeholder="All ICTA regions" options={regions} />
        {isAdmin && <Select value={p.assigned_to} onChange={(v) => setP('assigned_to', v)} placeholder="Anyone" options={choices.assignees} />}
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={p.breached === 'true'} onChange={(e) => setP('breached', e.target.checked ? 'true' : '')} /> Target missed only</label>
        <input placeholder="Search number, title, hub, serial" defaultValue={p.search || ''} onKeyDown={(e) => e.key === 'Enter' && setP('search', e.target.value)} onBlur={(e) => setP('search', e.target.value)} />
      </div>
      <ErrorBox error={tickets.error} />
      {!tickets.data ? <Loading what="tickets" /> : tickets.rows.length === 0 ? <Empty>No tickets match.</Empty> : (
        <>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Ticket</th><th>Pri.</th><th>Fault</th><th>Hub</th><th>Assigned to</th><th>Status</th><th>Response</th><th>Restoration</th><th>Reported</th></tr></thead>
              <tbody>{tickets.rows.map((t) => (
                <tr key={t.id} onClick={() => setOpen(t.id)} style={{ cursor: 'pointer' }}>
                  <td className="mono small">{t.number}</td>
                  <td><PriorityPill p={t.priority} label={t.priority_label} /></td>
                  <td>{t.title}<div className="muted small">{t.category_label}{t.institution_name ? ` · ${t.institution_name}` : ''}</div></td>
                  <td>{t.hub_name}<div className="muted small">{t.admin_region_name}</div></td>
                  <td className="small">{t.assigned_to_name || <span className="pill crit">Unassigned</span>}</td>
                  <td><span className={`pill ${STATUS_CLASS[t.status]}`}>{t.status_label}</span></td>
                  <td><SlaCell due={t.response_due} doneAt={t.arrived_at || t.resolved_at} label="Response" /></td>
                  <td><SlaCell due={t.restore_due} doneAt={t.resolved_at} label="Restoration" /></td>
                  <td className="small num">{dateTime(t.reported_at)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <Pager {...tickets.pager} />
        </>
      )}
      {creating && <TicketForm onClose={() => setCreating(false)} onSaved={(t) => { setCreating(false); tickets.reload(); setOpen(t.id); }} />}
      {open && <TicketDetail id={open} onClose={() => { setOpen(null); setP('ticket', ''); }} onChanged={tickets.reload} />}
    </>
  );
}
