import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, useApi } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import {
  CORES, coreLabel, Empty, ErrorBox, fmt, HUB_STATUS, Loading, Meter, Modal, PageHead, Pill, Select, toast,
} from '../components/ui.jsx';

export function HubForm({ hub, onClose, onSaved }) {
  const counties = useApi('/counties/');
  const subs = useApi('/subcontractors/');
  const sups = useApi('/users/', { role: 'supervisor', page_size: 500 });
  const planOf = (c) => hub?.plans?.find((p) => p.core === c)?.planned_km ?? '';
  const [f, setF] = useState({
    code: hub?.code || '', name: hub?.name || '', county: hub?.county || '', subcontractor: hub?.subcontractor || '',
    supervisor: hub?.supervisor || '', latitude: hub?.latitude ?? '', longitude: hub?.longitude ?? '',
    target_date: hub?.target_date || '', notes: hub?.notes || '',
    plans: Object.fromEntries(CORES.map((c) => [c, planOf(c)])),
  });
  const [err, setErr] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target ? e.target.value : e });
  const save = async () => {
    setErr('');
    const body = {
      ...f, subcontractor: f.subcontractor || null, supervisor: f.supervisor || null,
      latitude: f.latitude === '' ? null : f.latitude, longitude: f.longitude === '' ? null : f.longitude,
      target_date: f.target_date || null,
      plans: CORES.filter((c) => Number(f.plans[c]) > 0).map((c) => ({ core: c, planned_km: f.plans[c] })),
    };
    try {
      const saved = await api(hub ? `/hubs/${hub.id}/` : '/hubs/', { method: hub ? 'PATCH' : 'POST', body });
      toast('Hub saved');
      onSaved(saved);
    } catch (e) { setErr(e.message); }
  };
  const supList = Array.isArray(sups.data) ? sups.data : sups.data?.results || [];
  return (
    <Modal title={hub ? `Edit ${hub.name}` : 'New hub'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save hub</button></>}>
      <div className="form">
        <label>Hub code<input value={f.code} onChange={set('code')} placeholder="HUB-NAK-01" /></label>
        <label>Hub name<input value={f.name} onChange={set('name')} /></label>
        <label>County<Select value={f.county} onChange={set('county')} placeholder="Choose…" options={(counties.data || []).map((c) => ({ value: c.id, label: `${c.name} (${c.region_name})` }))} /></label>
        <label>Subcontractor<Select value={f.subcontractor} onChange={set('subcontractor')} placeholder="Unassigned" options={(subs.data || []).map((s) => ({ value: s.id, label: s.name }))} /></label>
        <label>Site supervisor<Select value={f.supervisor} onChange={set('supervisor')} placeholder="Unassigned" options={supList.map((u) => ({ value: u.id, label: u.full_name }))} /></label>
        <label>Target completion<input type="date" value={f.target_date} onChange={set('target_date')} /></label>
        <label>Latitude<input value={f.latitude} onChange={set('latitude')} placeholder="-0.7167" /></label>
        <label>Longitude<input value={f.longitude} onChange={set('longitude')} placeholder="36.4333" /></label>
        <div className="full small muted" style={{ marginTop: 6 }}>Planned (design) kilometres per core count</div>
        {CORES.map((c) => (
          <label key={c}>{coreLabel(c)} km
            <input type="number" step="0.001" min="0" value={f.plans[c]} onChange={(e) => setF({ ...f, plans: { ...f.plans, [c]: e.target.value } })} />
          </label>
        ))}
        <label className="full">Notes<textarea value={f.notes} onChange={set('notes')} /></label>
      </div>
    </Modal>
  );
}

export default function Hubs() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const p = Object.fromEntries(params.entries());
  const setP = (k, v) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); setParams(n, { replace: true }); };
  const regions = useApi('/regions/');
  const subs = useApi(user.effective_role === 'subcontractor' ? null : '/subcontractors/');
  const hubs = useApi('/hubs/', { page_size: 2000, region: p.region, status: p.status, subcontractor: p.subcontractor, search: p.search });
  const rows = hubs.data?.results || [];

  return (
    <>
      <PageHead title="Hubs & institutions" sub="Progress and stage are worked out from build logs, inspections and invoices">
        {hasRole(user, 'pm') && <button className="btn pri" onClick={() => setCreating(true)}>+ New hub</button>}
      </PageHead>
      <div className="filters">
        <input placeholder="Search code, name, county" defaultValue={p.search || ''} onKeyDown={(e) => e.key === 'Enter' && setP('search', e.target.value)} onBlur={(e) => setP('search', e.target.value)} style={{ width: 230 }} />
        <Select value={p.region} onChange={(v) => setP('region', v)} placeholder="All regions" options={(regions.data || []).map((r) => ({ value: r.id, label: r.name }))} />
        <Select value={p.status} onChange={(v) => setP('status', v)} placeholder="All stages" options={HUB_STATUS.map(([v, l]) => ({ value: v, label: l }))} />
        {subs.data && <Select value={p.subcontractor} onChange={(v) => setP('subcontractor', v)} placeholder="All subcontractors" options={subs.data.map((s) => ({ value: s.id, label: s.name }))} />}
        <span className="muted small">{hubs.data ? `${hubs.data.count} hubs` : ''}</span>
      </div>
      <ErrorBox error={hubs.error} />
      {hubs.loading && !hubs.data ? <Loading what="hubs" /> : rows.length === 0 ? <Empty>No hubs match these filters.</Empty> : (
        <div className="tablewrap">
          <table>
            <thead><tr><th>Code</th><th>Hub</th><th>County</th><th>Subcontractor</th><th className="r">Institutions</th><th className="r">Planned km</th><th className="r">Built km</th><th style={{ minWidth: 120 }}>Progress</th><th>Stage</th></tr></thead>
            <tbody>
              {rows.map((h) => (
                <tr key={h.id}>
                  <td className="mono small">{h.code}</td>
                  <td><Link to={`/hubs/${h.id}`}>{h.name}</Link></td>
                  <td>{h.county_name}<div className="muted small">{h.region_name}</div></td>
                  <td>{h.subcontractor_name || <span className="muted">—</span>}</td>
                  <td className="r num">{h.institutions_connected}/{h.institutions_total}</td>
                  <td className="r num">{fmt(h.summary.planned_km, 1)}</td>
                  <td className="r num">{fmt(h.summary.built_km, 1)}</td>
                  <td><Meter value={h.summary.progress} /></td>
                  <td><Pill status={h.summary.status}>{h.summary.status_label}</Pill></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && <HubForm onClose={() => setCreating(false)} onSaved={() => { setCreating(false); hubs.reload(); }} />}
    </>
  );
}
