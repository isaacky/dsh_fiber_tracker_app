import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { Empty, ErrorBox, fmt, Loading, Modal, notifyError, PageHead, Pager, Pill, SearchSelect, Select, toast } from '../components/ui.jsx';
import { useHubOptions } from './Logs.jsx';

export const EQ_TYPES = [['olt', 'OLT'], ['onu', 'ONU'], ['wac', 'WAC'], ['ap', 'Access point'], ['switch', 'Switch'], ['odf', 'ODF'], ['ups', 'UPS']];
export const EQ_STATUS = [['in_store', 'In store'], ['installed', 'Installed'], ['configured', 'Configured'], ['online', 'Online'], ['faulty', 'Faulty']];

function EquipmentForm({ onClose, onSaved }) {
  const hubOptions = useHubOptions();
  const [f, setF] = useState({ type: 'onu', model: '', serial: '', hub: '', institution: '', status: 'in_store', notes: '' });
  const insts = useApi(f.hub ? '/institutions/' : null, { hub: f.hub, page_size: 2000 });
  const instOptions = useMemo(() => (insts.data?.results || []).map((i) => ({ value: i.id, label: i.name, sub: i.category_label })), [insts.data]);
  const [err, setErr] = useState('');
  const save = async () => {
    try {
      await api('/equipment/', { method: 'POST', body: { ...f, institution: f.institution || null } });
      toast(`${f.type.toUpperCase()} ${f.serial} registered`); onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  return (
    <Modal title="Register equipment" onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save</button></>}>
      <div className="form">
        <label>Type<Select value={f.type} onChange={(v) => setF({ ...f, type: v })} options={EQ_TYPES.map(([v, l]) => ({ value: v, label: l }))} /></label>
        <label>Model<input value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} /></label>
        <label>Serial number<input value={f.serial} onChange={(e) => setF({ ...f, serial: e.target.value })} /></label>
        <label>Status<Select value={f.status} onChange={(v) => setF({ ...f, status: v })} options={EQ_STATUS.map(([v, l]) => ({ value: v, label: l }))} /></label>
        <label>Hub<SearchSelect value={f.hub} onChange={(v) => setF({ ...f, hub: v, institution: '' })} options={hubOptions} placeholder="Type hub name…" /></label>
        <label>Institution (ONU / AP)<SearchSelect value={f.institution} onChange={(v) => setF({ ...f, institution: v })} options={instOptions} placeholder={f.hub ? 'Blank = hub site' : 'Choose the hub first'} disabled={!f.hub} /></label>
        <label className="full">Notes<input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></label>
      </div>
    </Modal>
  );
}

export function EquipmentTable({ rows, onChanged }) {
  const { user } = useAuth();
  const canEdit = hasRole(user, 'pm', 'supervisor', 'subcontractor', 'inspector');
  if (!rows.length) return <Empty>No equipment registered.</Empty>;
  const setStatus = async (e, status) => {
    try { await api(`/equipment/${e.id}/`, { method: 'PATCH', body: { status } }); toast(`${e.type_label} ${e.serial} is now ${EQ_STATUS.find(([v]) => v === status)?.[1].toLowerCase()}`); onChanged(); } catch (x) { notifyError(x); }
  };
  return (
    <div className="tablewrap">
      <table>
        <thead><tr><th>Type</th><th>Model</th><th>Serial</th><th>Hub</th><th>Institution</th><th>Status</th></tr></thead>
        <tbody>{rows.map((e) => (
          <tr key={e.id}>
            <td>{e.type_label}</td><td>{e.model}</td><td className="mono small">{e.serial}</td>
            <td><Link to={`/hubs/${e.hub}`}>{e.hub_name}</Link></td>
            <td className="small">{e.institution_name || <span className="muted">Hub site</span>}</td>
            <td>{canEdit
              ? <Select value={e.status} onChange={(v) => setStatus(e, v)} options={EQ_STATUS.map(([v, l]) => ({ value: v, label: l }))} style={{ padding: '3px 6px' }} />
              : <Pill status={e.status}>{e.status_label}</Pill>}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export default function Equipment() {
  const { user } = useAuth();
  const [f, setF] = useState({ type: '', status: '', search: '' });
  const [adding, setAdding] = useState(false);
  const summary = useApi('/equipment/summary/');
  const list = usePaged('/equipment/', f, 50);
  const S = summary.data;
  return (
    <>
      <PageHead title="Equipment" sub="OLTs and WACs at hubs, ONUs and access points at institutions, tracked by serial number">
        {hasRole(user, 'pm', 'supervisor', 'subcontractor') && <button className="btn pri" onClick={() => setAdding(true)}>+ Register equipment</button>}
      </PageHead>
      {S && (
        <div className="card">
          <h3>Status by type</h3><div className="hint">Click a number to list those units</div>
          <div style={{ overflow: 'auto' }}>
            <table>
              <thead><tr><th>Type</th>{S.statuses.map((s) => <th key={s.code} className="r">{s.label}</th>)}<th className="r">Total</th></tr></thead>
              <tbody>{S.types.filter((t) => S.counts[t.code]).map((t) => {
                const c = S.counts[t.code];
                return (
                  <tr key={t.code}><td>{t.label}</td>
                    {S.statuses.map((s) => (
                      <td key={s.code} className="r num">
                        {c[s.code] ? <a href="#list" onClick={() => setF({ ...f, type: t.code, status: s.code })} style={s.code === 'faulty' ? { color: 'var(--crit)' } : undefined}>{fmt(c[s.code])}</a> : <span className="muted">0</span>}
                      </td>
                    ))}
                    <td className="r num"><b>{fmt(Object.values(c).reduce((a, b) => a + b, 0))}</b></td></tr>
                );
              })}</tbody>
            </table>
          </div>
        </div>
      )}
      <div className="filters" style={{ marginTop: 16 }} id="list">
        <Select value={f.type} onChange={(v) => setF({ ...f, type: v })} placeholder="All types" options={EQ_TYPES.map(([v, l]) => ({ value: v, label: l }))} />
        <Select value={f.status} onChange={(v) => setF({ ...f, status: v })} placeholder="All statuses" options={EQ_STATUS.map(([v, l]) => ({ value: v, label: l }))} />
        <input placeholder="Search serial, model, hub" value={f.search} onChange={(e) => setF({ ...f, search: e.target.value })} />

      </div>
      <ErrorBox error={list.error} />
      {!list.data ? <Loading /> : <><EquipmentTable rows={list.rows} onChanged={() => { list.reload(); summary.reload(); }} /><Pager {...list.pager} /></>}
      {adding && <EquipmentForm onClose={() => setAdding(false)} onSaved={() => { setAdding(false); list.reload(); summary.reload(); }} />}
    </>
  );
}
