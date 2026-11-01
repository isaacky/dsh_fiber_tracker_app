import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, download, useApi, usePaged } from '../api.js';
import Attachments from '../components/Attachments.jsx';
import { hasRole, useAuth } from '../auth.jsx';
import {
  ask, CORES, coreLabel, dateTime, Empty, ErrorBox, fmt, IconCheck, IconEdit, IconEye, IconX, Loading, Modal, money,
  notifyError, PageHead, Pager, Pill, SearchSelect, Select, toast, today,
} from '../components/ui.jsx';

export const ACTIVITIES = [
  ['trenching', 'Trenching'], ['duct_laying', 'Duct laying'], ['cable_installation', 'Cable installation'],
  ['aerial_stringing', 'Aerial stringing'], ['splicing', 'Splicing & termination'], ['reinstatement', 'Reinstatement'],
];
const BUILD = ['cable_installation', 'aerial_stringing'];

export function useHubOptions() {
  const hubs = useApi('/hubs/options_list/');
  return useMemo(() => (hubs.data || []).map((h) => ({ value: h.id, label: h.name, sub: `${h.code} · ${h.county}` })), [hubs.data]);
}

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

/* ---------------------------------------------------------------- record / edit */
export function LogForm({ log, onClose, onSaved }) {
  const hubOptions = useHubOptions();
  const mats = useApi('/materials/', { active: true });
  const matOptions = useMemo(() => (mats.data || []).map((m) => ({ value: m.id, label: m.name, sub: `${m.code} · ${m.unit}` })), [mats.data]);
  const unitOf = (id) => mats.data?.find((m) => m.id === Number(id))?.unit || '';
  const [f, setF] = useState(log ? {
    ...log, core: log.core ?? '', materials: log.materials.map((m) => ({ material: m.material, quantity: String(m.quantity) })),
  } : {
    date: today(), hub: '', activity: 'aerial_stringing', core: 48, km: '', casuals_skilled: 0, casuals_unskilled: 0, staff: 0,
    notes: '', latitude: null, longitude: null, materials: [],
  });
  const [touchedMats, setTouchedMats] = useState(!!log);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (touchedMats || !mats.data) return;
    setF((x) => ({ ...x, materials: suggestMaterials(mats.data, x.activity, x.core, x.km) }));
  }, [f.activity, f.core, f.km, mats.data, touchedMats]);

  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const setMat = (i, k, v) => { setTouchedMats(true); setF((x) => ({ ...x, materials: x.materials.map((m, j) => (j === i ? { ...m, [k]: v } : m)) })); };
  const gps = () => {
    if (!navigator.geolocation) { toast('This device has no GPS / location access', 'warn'); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => { setF((x) => ({ ...x, latitude: p.coords.latitude.toFixed(6), longitude: p.coords.longitude.toFixed(6) })); toast('Location attached', 'info'); },
      () => toast('Could not read your location — allow location access in the browser', 'warn'),
    );
  };

  const save = async () => {
    setErr('');
    if (!f.hub) { setErr('Choose the hub.'); return; }
    setBusy(true);
    const body = {
      date: f.date, hub: f.hub, activity: f.activity, core: f.core === '' ? null : Number(f.core),
      km: f.km || 0, casuals_skilled: Number(f.casuals_skilled) || 0, casuals_unskilled: Number(f.casuals_unskilled) || 0, staff: Number(f.staff) || 0, notes: f.notes,
      latitude: f.latitude || null, longitude: f.longitude || null,
      materials: f.materials.filter((m) => m.material && Number(m.quantity) > 0),
    };
    try {
      await api(log ? `/logs/${log.id}/` : '/logs/', { method: log ? 'PUT' : 'POST', body });
      toast(log ? 'Build log updated' : 'Daily build submitted — it now waits for supervisor approval');
      onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
    setBusy(false);
  };

  const needsCore = BUILD.includes(f.activity) || f.activity === 'splicing';
  return (
    <Modal title={log ? 'Edit build log' : 'Record daily build'} onClose={onClose} wide
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" disabled={busy} onClick={save}>{busy ? 'Saving…' : log ? 'Save changes' : 'Submit log'}</button></>}>
      <div className="form">
        <label>Date<input type="date" value={f.date} max={today()} onChange={(e) => set('date', e.target.value)} /></label>
        <label className="full">Hub<SearchSelect value={f.hub} onChange={(v) => set('hub', v)} options={hubOptions} placeholder="Type hub name, code or county…" /></label>
        <label>Activity<Select value={f.activity} onChange={(v) => set('activity', v)} options={ACTIVITIES.map(([v, l]) => ({ value: v, label: l }))} /></label>
        <label>Core count<Select value={f.core} onChange={(v) => set('core', v)} placeholder={needsCore ? undefined : 'Not applicable'} options={CORES.map((c) => ({ value: c, label: coreLabel(c) }))} /></label>
        <label>Distance (km)<input type="number" step="0.01" min="0" value={f.km} onChange={(e) => set('km', e.target.value)} /></label>
        <label>Skilled casuals<input type="number" min="0" value={f.casuals_skilled} onChange={(e) => set('casuals_skilled', e.target.value)} /></label>
        <label>Unskilled casuals<input type="number" min="0" value={f.casuals_unskilled} onChange={(e) => set('casuals_unskilled', e.target.value)} /></label>
        <label>Subcontractor staff<input type="number" min="0" value={f.staff} onChange={(e) => set('staff', e.target.value)} /></label>
        <div className="full">
          <div className="small" style={{ fontWeight: 500, color: 'var(--text-2)', marginBottom: 6 }}>
            Materials used {!touchedMats && f.materials.length > 0 && <span className="muted">(suggested from the distance — adjust to what was actually used)</span>}
          </div>
          {f.materials.map((m, i) => (
            <div className="row" key={i} style={{ marginBottom: 6, flexWrap: 'nowrap' }}>
              <SearchSelect style={{ flex: 3 }} value={m.material} onChange={(v) => setMat(i, 'material', v === '' ? '' : Number(v))} options={matOptions} placeholder="Type material name or SAP number…" />
              <input type="number" min="0" style={{ flex: 1, width: 100 }} value={m.quantity} onChange={(e) => setMat(i, 'quantity', e.target.value)} aria-label="Quantity" />
              <span className="muted small" style={{ width: 30 }}>{unitOf(m.material)}</span>
              <button className="btn sm icon" title="Remove" onClick={() => { setTouchedMats(true); setF((x) => ({ ...x, materials: x.materials.filter((_, j) => j !== i) })); }}><IconX /></button>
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

/* ---------------------------------------------------------------- review helpers */
export async function reviewLog(log, action) {
  let note = '';
  if (action === 'reject') {
    note = await ask({ title: 'Reject build log', message: `${log.hub_name} · ${log.date} · ${fmt(log.km, 2)} km`, label: 'Reason (the crew will see this)', required: true, multiline: true, confirmText: 'Reject log', danger: true });
    if (!note) return false;
  }
  try {
    await api(`/logs/${log.id}/${action}/`, { method: 'POST', body: { note } });
    toast(action === 'approve' ? 'Log approved' : 'Log rejected', action === 'approve' ? 'success' : 'warn');
    return true;
  } catch (e) { notifyError(e); return false; }
}

/* ---------------------------------------------------------------- view all details */
export function LogDetail({ id, onClose, onChanged }) {
  const { user } = useAuth();
  const log = useApi(`/logs/${id}/`);
  const [editing, setEditing] = useState(false);
  const d = log.data;
  const cost = user.can_see_costs;
  const act = async (a) => { if (await reviewLog(d, a)) { log.reload(); onChanged?.(); } };
  const canEdit = d && (hasRole(user, 'pm') || (d.status === 'submitted' && d.created_by === user.id));
  if (editing) return <LogForm log={d} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); log.reload(); onChanged?.(); }} />;
  return (
    <Modal title="Build log details" onClose={onClose} wide
      actions={d && <>
        {d.created_by === user.id && d.status === 'submitted' && hasRole(user, 'pm', 'supervisor') && <span className="muted small" style={{ marginRight: 'auto' }}>You recorded this log, so another supervisor or the PM must approve it.</span>}
        {canEdit && <button className="btn" onClick={() => setEditing(true)}>Edit</button>}
        {d.can_review && <><button className="btn danger" onClick={() => act('reject')}>Reject</button><button className="btn pri" onClick={() => act('approve')}>Approve</button></>}
        <button className="btn" onClick={onClose}>Close</button>
      </>}>
      {!d ? <Loading /> : (
        <>
          <div className="detail-grid">
            <div><div className="k">Hub</div><div className="v"><Link to={`/hubs/${d.hub}`} onClick={onClose}>{d.hub_name}</Link> <span className="mono muted small">{d.hub_code}</span></div></div>
            <div><div className="k">Date</div><div className="v">{d.date}</div></div>
            <div><div className="k">Status</div><div className="v"><Pill status={d.status}>{d.status_label}</Pill></div></div>
            <div><div className="k">Subcontractor</div><div className="v">{d.subcontractor_name || '—'}</div></div>
            <div><div className="k">Activity</div><div className="v">{d.activity_label}</div></div>
            <div><div className="k">Core count</div><div className="v">{d.core ? coreLabel(d.core) : '—'}</div></div>
            <div><div className="k">Distance</div><div className="v num">{fmt(d.km, 2)} km</div></div>
            <div><div className="k">Casuals: skilled / unskilled</div><div className="v num">{d.casuals_skilled} / {d.casuals_unskilled} <span className="muted small">({d.casuals} total)</span></div></div>
            <div><div className="k">Subcontractor staff</div><div className="v num">{d.staff}</div></div>
            <div><div className="k">Recorded by</div><div className="v">{d.created_by_name || '—'}<div className="muted small">{dateTime(d.created_at)}</div></div></div>
            <div><div className="k">Reviewed by</div><div className="v">{d.reviewed_by_name || '—'}<div className="muted small">{d.reviewed_at ? dateTime(d.reviewed_at) : ''}</div></div></div>
            <div><div className="k">GPS</div><div className="v">{d.latitude ? <a href={`https://www.openstreetmap.org/?mlat=${d.latitude}&mlon=${d.longitude}#map=16/${d.latitude}/${d.longitude}`} target="_blank" rel="noreferrer">{d.latitude}, {d.longitude}</a> : '—'}</div></div>
          </div>
          {d.review_note && <div className={`banner ${d.status === 'rejected' ? 'warn' : ''}`}><b>Review note:</b> {d.review_note}</div>}
          {d.notes && <div className="banner"><b>Notes:</b> {d.notes}</div>}
          <h3 style={{ margin: '6px 0 8px', fontSize: 14 }}>Materials used ({d.materials.length})</h3>
          {d.materials.length === 0 ? <Empty>No materials recorded.</Empty> : (
            <div className="tablewrap"><table>
              <thead><tr><th>SAP no.</th><th>Material</th><th className="r">Quantity</th><th>Unit</th>{cost && <><th className="r">Unit cost</th><th className="r">Cost</th></>}</tr></thead>
              <tbody>{d.materials.map((m, i) => (
                <tr key={i}><td className="mono small">{m.material_code}</td><td>{m.material_name}</td><td className="r num">{fmt(m.quantity, 2)}</td><td>{m.unit}</td>
                  {cost && <><td className="r num">{fmt(m.unit_cost, 2)}</td><td className="r num">{fmt(m.cost)}</td></>}</tr>
              ))}
                {cost && <tr><td colSpan={5} className="r"><b>Material cost</b></td><td className="r num"><b>{money(d.materials.reduce((s, m) => s + (m.cost || 0), 0))}</b></td></tr>}
              </tbody>
            </table></div>
          )}
          <Attachments type="daily_log" id={d.id} canUpload={canEdit || hasRole(user, 'pm', 'supervisor')} />
          {d.history?.length > 0 && (
            <>
              <h3 style={{ margin: '16px 0 8px', fontSize: 14 }}>History</h3>
              <table><tbody>{d.history.map((h, i) => (
                <tr key={i}><td className="small num">{dateTime(h.when)}</td><td>{h.change}</td><td className="small">{h.by || '—'}</td><td><Pill status={h.status}>{h.status}</Pill></td><td className="r num small">{fmt(h.km, 2)} km</td></tr>
              ))}</tbody></table>
            </>
          )}
        </>
      )}
    </Modal>
  );
}

/* ---------------------------------------------------------------- table */
export function LogTable({ rows, onChanged, selectable, selected, setSelected }) {
  const { user } = useAuth();
  const [viewing, setViewing] = useState(null);
  const [editing, setEditing] = useState(null);
  const canReviewRole = hasRole(user, 'pm', 'supervisor');
  if (!rows.length) return <Empty>No build logs match.</Empty>;
  const own = (l) => l.created_by === user.id;
  const canEdit = (l) => hasRole(user, 'pm') || (l.status === 'submitted' && own(l));
  const reviewable = (l) => canReviewRole && l.status === 'submitted' && !own(l);
  const pageIds = rows.filter(reviewable).map((l) => l.id);
  const allOn = pageIds.length > 0 && pageIds.every((id) => selected?.has(id));
  return (
    <>
      <div className="tablewrap">
        <table>
          <thead><tr>
            {selectable && <th><input type="checkbox" aria-label="Select all on this page" checked={allOn} disabled={!pageIds.length}
              onChange={(e) => { const n = new Set(selected); pageIds.forEach((id) => (e.target.checked ? n.add(id) : n.delete(id))); setSelected(n); }} /></th>}
            <th>Date</th><th>Hub</th><th>Activity</th><th>Core</th><th className="r">km</th><th className="r" title="Skilled / unskilled casuals">Casuals S / U</th><th className="r">Staff</th><th className="r">Materials</th><th>Status</th><th />
          </tr></thead>
          <tbody>
            {rows.map((l) => (
              <tr key={l.id}>
                {selectable && <td>{reviewable(l) && <input type="checkbox" aria-label="Select log" checked={selected.has(l.id)} onChange={(e) => { const n = new Set(selected); e.target.checked ? n.add(l.id) : n.delete(l.id); setSelected(n); }} />}</td>}
                <td className="num small">{l.date}</td>
                <td><Link to={`/hubs/${l.hub}`}>{l.hub_name}</Link><div className="muted small">{l.subcontractor_name}</div></td>
                <td>{l.activity_label}{l.notes && <div className="muted small" style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={l.notes}>{l.notes}</div>}</td>
                <td className="num">{l.core ? `${l.core}c` : '—'}</td>
                <td className="r num">{fmt(l.km, 2)}</td>
                <td className="r num" title={`${l.casuals_skilled} skilled, ${l.casuals_unskilled} unskilled`}>{l.casuals_skilled} / {l.casuals_unskilled}</td>
                <td className="r num">{l.staff}</td>
                <td className="r num" title={l.materials.map((m) => `${m.material_name} ${fmt(m.quantity)} ${m.unit}`).join('\n')}>{l.materials.length} items</td>
                <td><Pill status={l.status}>{l.status_label}</Pill>{own(l) && l.status === 'submitted' && canReviewRole && <div className="muted small">your log</div>}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button className="btn sm icon" title="View all details" aria-label="View all details" onClick={() => setViewing(l.id)}><IconEye /></button>{' '}
                  {reviewable(l) && <>
                    <button className="btn sm icon" title="Approve" aria-label="Approve" onClick={async () => { if (await reviewLog(l, 'approve')) onChanged(); }}><IconCheck /></button>{' '}
                    <button className="btn sm icon danger" title="Reject" aria-label="Reject" onClick={async () => { if (await reviewLog(l, 'reject')) onChanged(); }}><IconX /></button>{' '}
                  </>}
                  {canEdit(l) && onChanged && <button className="btn sm icon" title="Edit" aria-label="Edit" onClick={() => setEditing(l)}><IconEdit /></button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {viewing && <LogDetail id={viewing} onClose={() => setViewing(null)} onChanged={onChanged} />}
      {editing && <LogForm log={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
    </>
  );
}

/* ---------------------------------------------------------------- page */
export default function Logs() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState(new Set());
  const p = Object.fromEntries(params.entries());
  const setP = (k, v) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); setParams(n, { replace: true }); };
  const hubOptions = useHubOptions();
  const filters = { hub: p.hub, core: p.core, activity: p.activity, status: p.status, date_from: p.date_from, date_to: p.date_to, admin_region: p.admin_region, kplc_region: p.kplc_region, subcontractor: p.subcontractor };
  const logs = usePaged('/logs/', filters, 50);
  const canRecord = hasRole(user, 'pm', 'supervisor', 'subcontractor');
  const canReview = hasRole(user, 'pm', 'supervisor');
  const bulkApprove = async () => {
    try {
      const r = await api('/logs/bulk_approve/', { method: 'POST', body: { ids: [...selected] } });
      toast(`${r.approved} log${r.approved === 1 ? '' : 's'} approved${r.skipped_own ? ` · ${r.skipped_own} of your own skipped` : ''}`);
      setSelected(new Set()); logs.reload();
    } catch (e) { notifyError(e); }
  };
  const exportCsv = () => download('/logs/export/', filters, 'build-logs.csv').then(() => toast('Export downloaded', 'info')).catch(notifyError);

  return (
    <>
      <PageHead title="Daily build log" sub="Crews report daily: km per core count, materials used, skilled and unskilled casuals and staff on site. Another supervisor approves before quantities can be invoiced.">
        <button className="btn" onClick={exportCsv}>Export CSV</button>
        {canRecord && <button className="btn pri" onClick={() => setCreating(true)}>+ Record daily build</button>}
      </PageHead>
      <div className="filters">
        <SearchSelect value={p.hub} onChange={(v) => setP('hub', v)} options={hubOptions} placeholder="All hubs — type to search" style={{ minWidth: 240 }} />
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
      {!logs.data ? <Loading what="logs" /> : (
        <>
          <LogTable rows={logs.rows} onChanged={logs.reload} selectable={canReview} selected={selected} setSelected={setSelected} />
          <Pager {...logs.pager} />
        </>
      )}
      {creating && <LogForm onClose={() => setCreating(false)} onSaved={() => { setCreating(false); logs.reload(); }} />}
    </>
  );
}
