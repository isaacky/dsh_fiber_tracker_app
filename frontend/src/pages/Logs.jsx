import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, download, useApi } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import {
  CORES, coreLabel, Empty, ErrorBox, fmt, Loading, Modal, PageHead, Pill, Select, toast, today,
} from '../components/ui.jsx';

export const ACTIVITIES = [
  ['trenching', 'Trenching'], ['duct_laying', 'Duct laying'], ['cable_installation', 'Cable installation (underground)'],
  ['aerial_stringing', 'Aerial stringing'], ['splicing', 'Splicing & termination'], ['reinstatement', 'Reinstatement'],
];
const BUILD = ['cable_installation', 'aerial_stringing'];

function suggestMaterials(materials, activity, core, km) {
  const k = Number(km) || 0;
  const find = (fn) => materials.find(fn);
  const out = [];
  const add = (m, q) => m && q > 0 && out.push({ material: m.id, quantity: String(Math.round(q)) });
  if (BUILD.includes(activity)) add(find((m) => m.category === 'cable' && Number(m.core) === Number(core)), k * 1040);
  if (activity === 'aerial_stringing') add(find((m) => /pole/i.test(m.name)), k * 20);
  if (activity === 'trenching' || activity === 'duct_laying') {
    add(find((m) => m.category === 'duct' && /duct/i.test(m.name)), k * 1020);
    add(find((m) => m.category === 'duct' && /tape/i.test(m.name)), k * 1000);
  }
  if (activity === 'splicing') add(find((m) => m.category === 'closure'), 1);
  return out;
}

export function LogForm({ log, onClose, onSaved }) {
  const hubs = useApi('/hubs/options_list/');
  const mats = useApi('/materials/', { active: true });
  const [f, setF] = useState(log ? {
    ...log, core: log.core ?? '', materials: log.materials.map((m) => ({ material: m.material, quantity: String(m.quantity) })),
  } : {
    date: today(), hub: '', activity: 'cable_installation', core: 48, method: 'underground', km: '', casuals: 0, staff: 0,
    notes: '', latitude: null, longitude: null, materials: [],
  });
  const [touchedMats, setTouchedMats] = useState(!!log);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (touchedMats || !mats.data) return;
    setF((x) => ({ ...x, materials: suggestMaterials(mats.data, x.activity, x.core, x.km) }));
  }, [f.activity, f.core, f.km, mats.data, touchedMats]);

  const set = (k, v) => setF((x) => ({
    ...x, [k]: v, ...(k === 'activity' ? { method: v === 'aerial_stringing' ? 'aerial' : 'underground' } : {}),
  }));
  const setMat = (i, k, v) => { setTouchedMats(true); setF((x) => ({ ...x, materials: x.materials.map((m, j) => (j === i ? { ...m, [k]: v } : m)) })); };
  const gps = () => navigator.geolocation?.getCurrentPosition(
    (p) => setF((x) => ({ ...x, latitude: p.coords.latitude.toFixed(6), longitude: p.coords.longitude.toFixed(6) })),
    () => toast('Could not read GPS location'),
  );

  const save = async () => {
    setBusy(true); setErr('');
    const body = {
      date: f.date, hub: f.hub, activity: f.activity, core: f.core === '' ? null : Number(f.core), method: f.method,
      km: f.km || 0, casuals: Number(f.casuals) || 0, staff: Number(f.staff) || 0, notes: f.notes,
      latitude: f.latitude || null, longitude: f.longitude || null,
      materials: f.materials.filter((m) => m.material && Number(m.quantity) > 0),
    };
    try {
      await api(log ? `/logs/${log.id}/` : '/logs/', { method: log ? 'PUT' : 'POST', body });
      toast(log ? 'Log updated' : 'Daily log submitted for approval');
      onSaved();
    } catch (e) { setErr(e.message); }
    setBusy(false);
  };

  const needsCore = BUILD.includes(f.activity) || f.activity === 'splicing';
  return (
    <Modal title={log ? 'Edit build log' : 'Record daily build'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Submit log'}</button></>}>
      <div className="form">
        <label>Date<input type="date" value={f.date} max={today()} onChange={(e) => set('date', e.target.value)} /></label>
        <label>Hub<Select value={f.hub} onChange={(v) => set('hub', v)} placeholder="Choose hub…" options={(hubs.data || []).map((h) => ({ value: h.id, label: `${h.name} — ${h.county}` }))} /></label>
        <label>Activity<Select value={f.activity} onChange={(v) => set('activity', v)} options={ACTIVITIES.map(([v, l]) => ({ value: v, label: l }))} /></label>
        <label>Core count<Select value={f.core} onChange={(v) => set('core', v)} placeholder={needsCore ? undefined : 'Not applicable'} options={CORES.map((c) => ({ value: c, label: coreLabel(c) }))} /></label>
        <label>Method<Select value={f.method} onChange={(v) => set('method', v)} options={[{ value: 'underground', label: 'Underground' }, { value: 'aerial', label: 'Aerial' }]} /></label>
        <label>Distance (km)<input type="number" step="0.01" min="0" value={f.km} onChange={(e) => set('km', e.target.value)} /></label>
        <label>Casual labourers<input type="number" min="0" value={f.casuals} onChange={(e) => set('casuals', e.target.value)} /></label>
        <label>Subcontractor staff<input type="number" min="0" value={f.staff} onChange={(e) => set('staff', e.target.value)} /></label>
        <div className="full">
          <div className="small" style={{ fontWeight: 500, color: 'var(--text-2)', marginBottom: 6 }}>
            Materials used {!touchedMats && <span className="muted">(suggested from distance — adjust to actual)</span>}
          </div>
          {f.materials.map((m, i) => (
            <div className="row" key={i} style={{ marginBottom: 6 }}>
              <Select style={{ flex: 2 }} value={m.material} onChange={(v) => setMat(i, 'material', Number(v))} placeholder="Material…"
                options={(mats.data || []).map((x) => ({ value: x.id, label: `${x.code} ${x.name} (${x.unit})` }))} />
              <input type="number" min="0" style={{ flex: 1, width: 110 }} value={m.quantity} onChange={(e) => setMat(i, 'quantity', e.target.value)} />
              <button className="btn sm" onClick={() => { setTouchedMats(true); setF((x) => ({ ...x, materials: x.materials.filter((_, j) => j !== i) })); }}>✕</button>
            </div>
          ))}
          <button className="btn sm" onClick={() => { setTouchedMats(true); setF((x) => ({ ...x, materials: [...x.materials, { material: '', quantity: '' }] })); }}>+ Add material</button>
        </div>
        <label className="full">Notes / issues<textarea value={f.notes} onChange={(e) => set('notes', e.target.value)} placeholder="Blockages, wayleave issues, weather…" /></label>
        <div className="full row small">
          <button className="btn sm" onClick={gps}>Use my GPS location</button>
          <span className="muted">{f.latitude ? `${f.latitude}, ${f.longitude}` : 'No location attached'}</span>
        </div>
      </div>
    </Modal>
  );
}

export function LogTable({ rows, onChanged, selectable, selected, setSelected }) {
  const { user } = useAuth();
  const [editing, setEditing] = useState(null);
  const canReview = hasRole(user, 'pm', 'supervisor');
  if (!rows.length) return <Empty>No build logs.</Empty>;
  const review = async (log, action) => {
    let note = '';
    if (action === 'reject') { note = window.prompt('Reason for rejecting this log?') || ''; if (!note) return; }
    try { await api(`/logs/${log.id}/${action}/`, { method: 'POST', body: { note } }); toast(`Log ${action === 'approve' ? 'approved' : 'rejected'}`); onChanged(); } catch (e) { toast(e.message); }
  };
  const canEdit = (l) => hasRole(user, 'pm') || (l.status === 'submitted' && l.created_by === user.id);
  return (
    <>
      <div className="tablewrap">
        <table>
          <thead><tr>
            {selectable && <th />}
            <th>Date</th><th>Hub</th><th>Activity</th><th>Core</th><th className="r">km</th><th className="r">Casuals</th><th className="r">Staff</th><th>Materials</th><th>Status</th><th />
          </tr></thead>
          <tbody>
            {rows.map((l) => (
              <tr key={l.id}>
                {selectable && <td>{l.status === 'submitted' && <input type="checkbox" checked={selected.has(l.id)} onChange={(e) => { const n = new Set(selected); e.target.checked ? n.add(l.id) : n.delete(l.id); setSelected(n); }} />}</td>}
                <td className="num small">{l.date}</td>
                <td><Link to={`/hubs/${l.hub}`}>{l.hub_name}</Link><div className="muted small">{l.subcontractor_name}</div></td>
                <td>{l.activity_label}{l.method === 'aerial' && l.activity !== 'aerial_stringing' ? ' (aerial)' : ''}</td>
                <td className="num">{l.core ? `${l.core}c` : '—'}</td>
                <td className="r num">{fmt(l.km, 2)}</td>
                <td className="r num">{l.casuals}</td>
                <td className="r num">{l.staff}</td>
                <td className="small muted" style={{ maxWidth: 280 }}>
                  {l.materials.map((m) => `${m.material_name} ${fmt(m.quantity)} ${m.unit}`).join('; ')}
                  {l.notes && <div style={{ color: 'var(--text-2)' }}>{l.notes}</div>}
                </td>
                <td>
                  <Pill status={l.status}>{l.status_label}</Pill>
                  {l.review_note && <div className="muted small">{l.review_note}</div>}
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {canReview && l.status === 'submitted' && <>
                    <button className="btn sm" onClick={() => review(l, 'approve')}>Approve</button>{' '}
                    <button className="btn sm danger" onClick={() => review(l, 'reject')}>Reject</button>{' '}
                  </>}
                  {canEdit(l) && onChanged && <button className="btn sm" onClick={() => setEditing(l)}>Edit</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && <LogForm log={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
    </>
  );
}

export default function Logs() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState(new Set());
  const p = Object.fromEntries(params.entries());
  const setP = (k, v) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); setParams(n, { replace: true }); };
  const hubs = useApi('/hubs/options_list/');
  const filters = { hub: p.hub, core: p.core, activity: p.activity, status: p.status, date_from: p.date_from, date_to: p.date_to, region: p.region, subcontractor: p.subcontractor };
  const logs = useApi('/logs/', { ...filters, page_size: 300 });
  const canRecord = hasRole(user, 'pm', 'supervisor', 'subcontractor');
  const canReview = hasRole(user, 'pm', 'supervisor');
  const rows = logs.data?.results || [];
  const bulkApprove = async () => {
    const r = await api('/logs/bulk_approve/', { method: 'POST', body: { ids: [...selected] } });
    toast(`${r.approved} logs approved`); setSelected(new Set()); logs.reload();
  };

  return (
    <>
      <PageHead title="Daily build log" sub="Crews report daily: km per core count, materials used, casuals and staff on site. Supervisors approve before quantities can be invoiced.">
        <button className="btn" onClick={() => download('/logs/export/', filters, 'build-logs.csv').catch((e) => toast(e.message))}>Export CSV</button>
        {canRecord && <button className="btn pri" onClick={() => setCreating(true)}>+ Record daily build</button>}
      </PageHead>
      <div className="filters">
        <Select value={p.hub} onChange={(v) => setP('hub', v)} placeholder="All hubs" options={(hubs.data || []).map((h) => ({ value: h.id, label: h.name }))} />
        <Select value={p.core} onChange={(v) => setP('core', v)} placeholder="All cores" options={CORES.map((c) => ({ value: c, label: coreLabel(c) }))} />
        <Select value={p.activity} onChange={(v) => setP('activity', v)} placeholder="All activities" options={ACTIVITIES.map(([v, l]) => ({ value: v, label: l }))} />
        <Select value={p.status} onChange={(v) => setP('status', v)} placeholder="Any status" options={[{ value: 'submitted', label: 'Awaiting approval' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Rejected' }]} />
        <input type="date" value={p.date_from || ''} onChange={(e) => setP('date_from', e.target.value)} title="From" />
        <input type="date" value={p.date_to || ''} onChange={(e) => setP('date_to', e.target.value)} title="To" />
        {Object.values(filters).some(Boolean) && <button className="btn sm" onClick={() => setParams({}, { replace: true })}>Clear filters</button>}
        <span className="spacer" />
        {canReview && selected.size > 0 && <button className="btn pri sm" onClick={bulkApprove}>Approve {selected.size} selected</button>}
      </div>
      <ErrorBox error={logs.error} />
      {logs.data && (
        <div className="muted small" style={{ marginBottom: 8 }}>
          {logs.data.count} logs · {fmt(rows.filter((l) => BUILD.includes(l.activity)).reduce((s, l) => s + Number(l.km), 0), 1)} km cable shown
          {logs.data.count > rows.length ? ` (latest ${rows.length} — narrow filters or export CSV for all)` : ''}
        </div>
      )}
      {!logs.data ? <Loading what="logs" /> : (
        <LogTable rows={rows} onChanged={logs.reload} selectable={canReview} selected={selected} setSelected={setSelected} />
      )}
      {creating && <LogForm onClose={() => setCreating(false)} onSaved={() => { setCreating(false); logs.reload(); }} />}
    </>
  );
}
