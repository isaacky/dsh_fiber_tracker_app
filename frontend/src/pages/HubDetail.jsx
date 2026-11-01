import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { coreColor } from '../components/chartTheme.js';
import {
  coreLabel, Empty, ErrorBox, fmt, Kpi, Loading, Modal, money, notifyError, Pager, Pill, Select, shortDate, toast,
} from '../components/ui.jsx';
import HubRoutes from '../components/HubRoutes.jsx';
import { EquipmentTable } from './Equipment.jsx';
import { HubForm } from './Hubs.jsx';
import { InspectionForm, InspectionTable } from './Inspections.jsx';
import { InvoiceView } from './Invoices.jsx';
import { LogTable } from './Logs.jsx';

const STAGES = [
  ['in_progress', 'Build started'], ['built', 'Build complete (100% of design km)'], ['pre_commissioned', 'Pre-commissioning passed'],
  ['commissioned', 'Commissioning passed'], ['invoiced', 'Invoiced to ICTA'], ['paid', 'Paid'],
];
const ORDER = ['not_started', 'in_progress', 'built', 'pre_commissioned', 'commissioned', 'invoiced', 'paid'];
const CATEGORIES = [
  ['primary_school', 'Primary school'], ['secondary_school', 'Secondary school'], ['tvet', 'TVET college'], ['university', 'University'],
  ['hospital', 'Hospital'], ['health_centre', 'Health centre'], ['dispensary', 'Dispensary'], ['police', 'Police station'],
  ['huduma', 'Huduma centre'], ['county_office', 'County office'], ['chief_office', "Chief's office"], ['other', 'Other'],
];

function InstitutionForm({ hub, onClose, onSaved }) {
  const [f, setF] = useState({ name: '', category: 'primary_school', contact_person: '', phone: '', latitude: '', longitude: '' });
  const [err, setErr] = useState('');
  const save = async () => {
    try {
      await api('/institutions/', { method: 'POST', body: { ...f, hub: hub.id, latitude: f.latitude || null, longitude: f.longitude || null } });
      toast(`${f.name} added to ${hub.name}`);
      onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  return (
    <Modal title={`Add institution to ${hub.name}`} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Add</button></>}>
      <div className="form">
        <label className="full">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <label>Category<Select value={f.category} onChange={(v) => setF({ ...f, category: v })} options={CATEGORIES.map(([v, l]) => ({ value: v, label: l }))} /></label>
        <label>Contact person<input value={f.contact_person} onChange={(e) => setF({ ...f, contact_person: e.target.value })} /></label>
        <label>Phone<input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></label>
        <label>Latitude<input value={f.latitude} onChange={(e) => setF({ ...f, latitude: e.target.value })} /></label>
        <label>Longitude<input value={f.longitude} onChange={(e) => setF({ ...f, longitude: e.target.value })} /></label>
      </div>
    </Modal>
  );
}

function InvoicePreview({ hub, onClose, onDone }) {
  const preview = useApi('/invoices/preview/', { hub: hub.id });
  const [err, setErr] = useState('');
  const generate = async () => {
    try { const inv = await api('/invoices/generate/', { method: 'POST', body: { hub: hub.id } }); toast(`Invoice ${inv.number} created as a draft`); onDone(inv); } catch (e) { setErr(e.message); notifyError(e); }
  };
  const c = preview.data;
  return (
    <Modal title={`Invoice preview — ${hub.name}`} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn pri" disabled={!c || c.problems.length > 0 || !c.lines.length} onClick={generate}>Generate invoice</button></>}>
      {!c ? <Loading /> : (
        <>
          {c.problems.map((p) => <div key={p} className="banner warn">{p}</div>)}
          <table>
            <thead><tr><th>Description</th><th className="r">Qty</th><th>Unit</th><th className="r">Rate</th><th className="r">Amount</th></tr></thead>
            <tbody>
              {c.lines.map((l) => <tr key={l.rate_code}><td>{l.description}</td><td className="r num">{fmt(l.quantity, l.unit === 'km' ? 2 : 0)}</td><td>{l.unit}</td><td className="r num">{fmt(l.rate)}</td><td className="r num">{fmt(l.amount)}</td></tr>)}
              <tr><td colSpan={4} className="r">Subtotal</td><td className="r num">{fmt(c.subtotal)}</td></tr>
              <tr><td colSpan={4} className="r">Less retention ({fmt(c.retention_percent)}%)</td><td className="r num">−{fmt(c.retention)}</td></tr>
              <tr><td colSpan={4} className="r">VAT ({fmt(c.vat_percent)}%)</td><td className="r num">{fmt(c.vat)}</td></tr>
              <tr><td colSpan={4} className="r"><b>Total payable</b></td><td className="r num"><b>{money(c.total)}</b></td></tr>
            </tbody>
          </table>
          <p className="muted small">Quantities come from approved build logs (capped at design km) and equipment marked installed, configured or online.</p>
        </>
      )}
    </Modal>
  );
}

export default function HubDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const [tab, setTab] = useState('overview');
  const [modal, setModal] = useState(null);
  const hub = useApi(`/hubs/${id}/`);
  const insts = usePaged(tab === 'inst' ? '/institutions/' : null, { hub: id }, 25);
  const logs = usePaged(tab === 'logs' ? '/logs/' : null, { hub: id }, 25);
  const eq = usePaged(tab === 'equip' ? '/equipment/' : null, { hub: id }, 25);
  const insp = usePaged(tab === 'insp' ? '/inspections/' : null, { hub: id }, 25);

  if (hub.error) return <ErrorBox error={hub.error} />;
  if (!hub.data) return <Loading what="hub" />;
  const h = hub.data;
  const s = h.summary;
  const si = ORDER.indexOf(s.status);
  const reloadAll = () => { hub.reload(); insp.reload(); eq.reload(); insts.reload(); };

  return (
    <>
      <p><Link to="/hubs">← All hubs</Link></p>
      <div className="topbar">
        <div>
          <h1>{h.name}</h1>
          <div className="sub"><span className="mono">{h.code}</span> · {h.county_name} County · ICTA region: {h.admin_region_name || '—'} · KPLC region: {h.kplc_region_name || '—'}</div>
          <div className="sub">{h.subcontractor_name || 'No subcontractor'}{h.supervisor_name ? ` · Supervisor ${h.supervisor_name}` : ''}</div>
        </div>
        <div className="row"><Pill status={s.status}>{s.status_label}</Pill>{hasRole(user, 'pm') && <button className="btn" onClick={() => setModal('edit')}>Edit hub</button>}</div>
      </div>
      <div className="tabs">
        {[['overview', 'Overview'], ['inst', `Institutions (${h.institutions_total})`], ['routes', 'Routes & as-built'], ['logs', 'Build logs'], ['equip', 'Equipment'], ['insp', 'Inspections']].map(([k, l]) => (
          <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>

      {tab === 'overview' && (
        <>
          <div className="grid kpis">
            <Kpi label="Fibre built" value={fmt(s.built_km, 1)} unit="km" pct={s.progress} foot={`${fmt(s.progress * 100, 1)}% of ${fmt(s.planned_km, 1)} km design`} />
            <Kpi label="Institutions connected" value={`${h.institutions_connected} / ${h.institutions_total}`} />
            <Kpi label="Started" value={h.start_date ? shortDate(h.start_date) : '—'} foot={h.target_date ? `Target ${shortDate(h.target_date)}` : 'No target date set'} />
          </div>
          <div className="grid cols2" style={{ marginTop: 14 }}>
            <div className="card">
              <h3>Build by core count</h3><div className="hint">Design vs installed km (capped at design)</div>
              {h.plans.length === 0 ? <Empty>No design quantities yet.</Empty> : h.plans.map((p) => {
                const b = s.built[String(p.core)] || 0;
                const pct = Math.min(1, b / p.planned_km);
                return (
                  <div key={p.core} style={{ display: 'grid', gridTemplateColumns: '110px 1fr 110px', gap: 10, alignItems: 'center', margin: '8px 0' }} title={`${fmt(b, 2)} of ${fmt(p.planned_km, 2)} km`}>
                    <span className="small">{coreLabel(p.core)}</span>
                    <div className="meter" style={{ height: 10, marginTop: 0 }}><i style={{ width: `${pct * 100}%`, background: coreColor(p.core) }} /></div>
                    <span className="num small" style={{ textAlign: 'right' }}>{fmt(b, 1)} / {fmt(p.planned_km, 1)}</span>
                  </div>
                );
              })}
            </div>
            <div className="card">
              <h3>Stage gates</h3><div className="hint">Invoicing unlocks only after commissioning passes</div>
              {STAGES.map(([k, l]) => {
                const done = ORDER.indexOf(k) <= si;
                return <div key={k} className="row" style={{ padding: '6px 0', borderBottom: '1px solid var(--line)' }}><Pill status={done ? 'passed' : ''}>{done ? 'Done' : 'Pending'}</Pill>{l}</div>;
              })}
              {s.last_pre_commissioning?.outcome === 'failed' && s.status === 'built' && <div className="banner warn" style={{ marginTop: 10 }}>Last pre-commissioning ({shortDate(s.last_pre_commissioning.date)}) failed — re-inspection needed.</div>}
              {s.last_commissioning?.outcome === 'failed' && s.status === 'pre_commissioned' && <div className="banner warn" style={{ marginTop: 10 }}>Last commissioning ({shortDate(s.last_commissioning.date)}) failed — re-inspection needed.</div>}
              <div className="row" style={{ marginTop: 12 }}>
                {s.status === 'built' && hasRole(user, 'pm', 'inspector') && <button className="btn pri" onClick={() => setModal('pre_commissioning')}>Start pre-commissioning</button>}
                {s.status === 'pre_commissioned' && hasRole(user, 'pm', 'inspector') && <button className="btn pri" onClick={() => setModal('commissioning')}>Start commissioning</button>}
                {s.status === 'commissioned' && hasRole(user, 'pm', 'finance') && <button className="btn pri" onClick={() => setModal('invoice')}>Prepare invoice</button>}
                {s.invoice && hasRole(user, 'pm', 'finance', 'icta') && <button className="btn" onClick={() => setModal({ invoice: s.invoice.id })}>Invoice {s.invoice.number}</button>}
              </div>
            </div>
          </div>
        </>
      )}

      {tab === 'inst' && (
        <>
          <div className="row" style={{ marginBottom: 10 }}><span className="spacer" />{hasRole(user, 'pm', 'supervisor') && <button className="btn pri" onClick={() => setModal('inst')}>+ Add institution</button>}</div>
          {!insts.data ? <Loading /> : (
            <div className="tablewrap"><table>
              <thead><tr><th>Institution</th><th>Category</th><th>Contact</th><th>Connected</th></tr></thead>
              <tbody>{insts.rows.map((i) => (
                <tr key={i.id}><td>{i.name}</td><td>{i.category_label}</td><td className="small">{i.contact_person} {i.phone}</td>
                  <td>{i.connected ? <Pill status="passed">Connected {i.connected_on ? shortDate(i.connected_on) : ''}</Pill> : <Pill status="">Not yet</Pill>}</td></tr>
              ))}</tbody>
            </table></div>
          )}
          <Pager {...insts.pager} />
        </>
      )}
      {tab === 'routes' && <HubRoutes hub={h} summary={s} onChanged={hub.reload} />}
      {tab === 'logs' && (logs.data ? <><LogTable rows={logs.rows} onChanged={() => { logs.reload(); hub.reload(); }} /><Pager {...logs.pager} /></> : <Loading />)}
      {tab === 'equip' && (eq.data ? <><EquipmentTable rows={eq.rows} onChanged={eq.reload} /><Pager {...eq.pager} /></> : <Loading />)}
      {tab === 'insp' && (insp.data ? <><InspectionTable rows={insp.rows} /><Pager {...insp.pager} /></> : <Loading />)}

      {modal === 'edit' && <HubForm hub={h} onClose={() => setModal(null)} onSaved={() => { setModal(null); hub.reload(); }} />}
      {modal === 'inst' && <InstitutionForm hub={h} onClose={() => setModal(null)} onSaved={() => { setModal(null); reloadAll(); }} />}
      {(modal === 'pre_commissioning' || modal === 'commissioning') && (
        <InspectionForm hubId={h.id} kind={modal} onClose={() => setModal(null)} onSaved={() => { setModal(null); reloadAll(); }} />
      )}
      {modal === 'invoice' && <InvoicePreview hub={h} onClose={() => setModal(null)} onDone={(inv) => { hub.reload(); setModal({ invoice: inv.id }); }} />}
      {modal?.invoice && <InvoiceView id={modal.invoice} onClose={() => setModal(null)} onChanged={hub.reload} />}
    </>
  );
}
