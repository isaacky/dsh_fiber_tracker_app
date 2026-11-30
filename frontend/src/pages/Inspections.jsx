import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, download, useApi, usePaged } from '../api.js';
import Attachments from '../components/Attachments.jsx';
import { hasRole, useAuth } from '../auth.jsx';
import { Empty, ErrorBox, Loading, Modal, notifyError, PageHead, Pager, Pill, Select, toast, today, useClientPage } from '../components/ui.jsx';

const KIND_LABEL = { pre_commissioning: 'Pre-commissioning', commissioning: 'Commissioning' };

const STEPS = [['installed', 'Installed'], ['powered', 'Powered'], ['configured', 'Configured'], ['tested', 'Tested']];
const km = (v) => (v == null ? '—' : Number(v).toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 }));

/** Design / built / approved km per core (from the hub's logs, or as recorded on an inspection). */
export function BuildSummary({ data }) {
  if (!data?.cores?.length) return <div className="muted small">No design km or build logs on this hub.</div>;
  const t = data.total;
  return (
    <div className="tablewrap">
      <table>
        <thead><tr><th>Core</th><th className="r">Design km</th><th className="r">Built km</th><th className="r">Approved km</th><th className="r">Built %</th></tr></thead>
        <tbody>
          {data.cores.map((r) => (
            <tr key={r.core}><td>{r.label}</td><td className="r num">{km(r.design_km)}</td><td className="r num">{km(r.built_km)}</td><td className="r num">{km(r.approved_km)}</td><td className="r num">{r.pct == null ? '—' : `${r.pct}%`}</td></tr>
          ))}
          <tr style={{ fontWeight: 600 }}><td>All cores</td><td className="r num">{km(t.design_km)}</td><td className="r num">{km(t.built_km)}</td><td className="r num">{km(t.approved_km)}</td><td className="r num">{t.pct == null ? '—' : `${t.pct}%`}</td></tr>
        </tbody>
      </table>
    </div>
  );
}

function EquipmentChecks({ groups, checks, setCheck }) {
  const units = groups.flatMap((g) => g.equipment);
  const empty = groups.filter((g) => g.institution && !g.equipment.length);
  const tickAll = (list) => list.forEach((e) => STEPS.forEach(([k]) => setCheck(e.id, k, true)));
  if (!units.length) return <div className="banner warn">No equipment is registered as installed on this hub. Record installations (Equipment page or the phone app) before pre-commissioning.</div>;
  return (
    <>
      <div className="row"><span className="muted small">{units.filter((e) => STEPS.every(([k]) => checks[e.id]?.[k])).length} of {units.length} units fully ticked</span><span className="spacer" /><button className="btn sm" onClick={() => tickAll(units)}>Tick everything</button></div>
      {groups.filter((g) => g.equipment.length).map((g) => (
        <div key={g.institution ?? 'site'} className="eq-group">
          <div className="check-section row"><span>{g.name}</span>{g.category && <span className="muted small">{g.category}</span>}<span className="spacer" /><button className="btn sm" onClick={() => tickAll(g.equipment)}>Tick all here</button></div>
          {g.equipment.map((e) => {
            const c = checks[e.id] || {};
            const incomplete = STEPS.some(([k]) => !c[k]);
            return (
              <div key={e.id} className="check-item">
                <div><b>{e.type_label}</b> {e.model} <span className="mono muted small">{e.serial}</span></div>
                <div className="opts">
                  {STEPS.map(([k, l]) => (
                    <label key={k} className={c[k] ? 'on-pass' : ''}><input type="checkbox" checked={!!c[k]} onChange={(x) => setCheck(e.id, k, x.target.checked)} />{l}</label>
                  ))}
                </div>
                <input className="rem" placeholder={incomplete ? 'Remark (required if any box is not ticked)' : 'Remark'} value={c.remark || ''} onChange={(x) => setCheck(e.id, 'remark', x.target.value)} />
              </div>
            );
          })}
        </div>
      ))}
      {empty.length > 0 && <div className="banner warn" style={{ marginTop: 8 }}>No equipment registered at {empty.length} institution(s): {empty.map((g) => g.name).join(', ')}.</div>}
    </>
  );
}

export function InspectionForm({ hubId, kind, onClose, onSaved }) {
  const { user } = useAuth();
  const prep = useApi('/inspections/prepare/', { hub: hubId, kind });
  const template = prep.data?.template;
  const groups = prep.data?.equipment || [];
  const units = useMemo(() => groups.flatMap((g) => g.equipment), [groups]);
  const [answers, setAnswers] = useState({});
  const [checks, setChecks] = useState({});
  const [f, setF] = useState({ date: today(), inspector_name: user.full_name, client_representative: '', remarks: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const items = template?.items || [];
  const answered = items.filter((i) => answers[i.id]?.result).length;
  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length;
  const eqFails = units.filter((e) => STEPS.some(([k]) => !checks[e.id]?.[k])).length;
  const setA = (id, k, v) => setAnswers((a) => ({ ...a, [id]: { ...a[id], [k]: v } }));
  const setCheck = (id, k, v) => setChecks((c) => ({ ...c, [id]: { ...c[id], [k]: v } }));
  const allPass = () => setAnswers(Object.fromEntries(items.map((i) => [i.id, { ...answers[i.id], result: answers[i.id]?.result || 'pass' }])));
  const needsRemark = units.find((e) => STEPS.some(([k]) => !checks[e.id]?.[k]) && !(checks[e.id]?.remark || '').trim());
  const willFail = fails + eqFails > 0;

  const submit = async () => {
    if (needsRemark) { setErr(`Add a remark for ${needsRemark.type_label} ${needsRemark.serial} — not every box is ticked.`); return; }
    setBusy(true); setErr('');
    try {
      const r = await api('/inspections/', {
        method: 'POST',
        body: {
          hub: hubId, kind, ...f,
          results: items.map((i) => ({ item: i.id, result: answers[i.id]?.result, remark: answers[i.id]?.remark || '' })),
          equipment_checks: units.map((e) => ({ equipment: e.id, ...Object.fromEntries(STEPS.map(([k]) => [k, !!checks[e.id]?.[k]])), remark: (checks[e.id]?.remark || '').trim() })),
        },
      });
      toast(r.outcome === 'passed' ? `${KIND_LABEL[kind]} passed — hub moves to the next stage` : `${KIND_LABEL[kind]} failed — the hub needs re-inspection`, r.outcome === 'passed' ? 'success' : 'warn', 6000);
      onSaved(r);
    } catch (e) { setErr(e.message); notifyError(e); }
    setBusy(false);
  };

  let section = null;
  return (
    <Modal title={`${KIND_LABEL[kind]} inspection`} onClose={onClose} wide
      actions={<>
        <span className="muted small" style={{ marginRight: 'auto' }}>{answered}/{items.length} answered · {fails} fail{fails === 1 ? '' : 's'}{kind === 'pre_commissioning' ? ` · ${eqFails} unit(s) not fully ticked` : ''} → {willFail ? 'will FAIL' : answered === items.length ? 'will PASS' : 'incomplete'}</span>
        <span className="error">{err}</span>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn pri" disabled={busy || !template || answered < items.length} onClick={submit}>Submit inspection</button>
      </>}>
      <div className="form">
        <label>Date<input type="date" value={f.date} max={today()} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label>Inspector<input value={f.inspector_name} onChange={(e) => setF({ ...f, inspector_name: e.target.value })} /></label>
        <label>ICTA representative<input value={f.client_representative} onChange={(e) => setF({ ...f, client_representative: e.target.value })} placeholder="Name of ICTA witness" /></label>
      </div>
      <ErrorBox error={prep.error} />
      {!prep.data ? <Loading what="checklist" /> : !template ? <div className="banner warn" style={{ marginTop: 12 }}>No active checklist for this inspection type.</div> : (
        <>
          <div className="check-section" style={{ marginTop: 14 }}>Fibre built</div>
          <BuildSummary data={prep.data.build_summary} />
          {kind === 'pre_commissioning' && (
            <>
              <div className="check-section" style={{ marginTop: 14 }}>Institutions and equipment</div>
              <EquipmentChecks groups={groups} checks={checks} setCheck={setCheck} />
            </>
          )}
          <div className="row" style={{ marginTop: 14 }}><span className="muted small">{template.name} v{template.version}</span><span className="spacer" /><button className="btn sm" onClick={allPass}>Mark unanswered as Pass</button></div>
          {items.map((it, n) => {
            const a = answers[it.id] || {};
            const head = it.section && it.section !== section ? <div className="check-section">{(section = it.section)}</div> : null;
            return (
              <div key={it.id}>
                {head}
                <div className="check-item">
                  <div>{n + 1}. {it.text}</div>
                  <div className="opts">
                    {[['pass', 'Pass'], ['fail', 'Fail'], ['na', 'N/A']].map(([v, l]) => (
                      <label key={v} className={a.result === v ? `on-${v}` : ''}>
                        <input type="radio" name={`r${it.id}`} checked={a.result === v} onChange={() => setA(it.id, 'result', v)} />{l}
                      </label>
                    ))}
                  </div>
                  {(a.result === 'fail' || a.remark) && (
                    <input className="rem" placeholder={a.result === 'fail' ? 'Remark (required for a fail)' : 'Remark'} value={a.remark || ''} onChange={(e) => setA(it.id, 'remark', e.target.value)} />
                  )}
                </div>
              </div>
            );
          })}
          <label className="form" style={{ marginTop: 12 }}><span className="small">General remarks</span><textarea value={f.remarks} onChange={(e) => setF({ ...f, remarks: e.target.value })} /></label>
        </>
      )}
    </Modal>
  );
}

/** Certificate (passed) or inspection report (failed) as a PDF. */
export function downloadCertificate(i) {
  return download(`/inspections/${i.id}/certificate/`, null, `${i.certificate_number || `inspection-${i.id}`}.pdf`).catch(notifyError);
}

export function InspectionView({ id, onClose }) {
  const ins = useApi(`/inspections/${id}/`);
  const d = ins.data;
  return (
    <Modal title={d ? `${d.kind_label} — ${d.hub_name}` : 'Inspection'} onClose={onClose}
      actions={<>{d && <button className="btn pri" onClick={() => downloadCertificate(d)}>{d.outcome === 'passed' && d.kind !== 'preventive' ? 'Download certificate (PDF)' : 'Download report (PDF)'}</button>}<button className="btn" onClick={onClose}>Close</button></>}>
      {!d ? <Loading /> : (
        <>
          <div className="row" style={{ marginBottom: 10 }}>
            <span>{d.date}</span><span className="muted">·</span><span>{d.inspector_name}</span>
            {d.client_representative && <><span className="muted">· ICTA:</span><span>{d.client_representative}</span></>}
            <Pill status={d.outcome}>{d.outcome === 'passed' ? 'Passed' : 'Failed'}</Pill>
            <span className="mono muted small">{d.certificate_number}</span>
          </div>
          {d.build_summary?.cores && <><div className="check-section">Fibre built</div><BuildSummary data={d.build_summary} /></>}
          {d.equipment_checks?.length > 0 && (
            <>
              <div className="check-section" style={{ marginTop: 10 }}>Institutions and equipment — {d.counts.equipment_ok} of {d.counts.equipment} fully OK</div>
              <div className="tablewrap"><table>
                <thead><tr><th>Place</th><th>Equipment</th>{STEPS.map(([k, l]) => <th key={k} className="c">{l}</th>)}<th>Remark</th></tr></thead>
                <tbody>{d.equipment_checks.map((c) => (
                  <tr key={c.equipment ?? c.serial}><td className="small">{c.institution_name || 'Hub site'}</td><td>{c.type_label} {c.model} <span className="mono muted small">{c.serial}</span></td>
                    {STEPS.map(([k]) => <td key={k} className="c">{c[k] ? '✓' : <b style={{ color: 'var(--crit)' }}>✗</b>}</td>)}<td className="small">{c.remark}</td></tr>
                ))}</tbody>
              </table></div>
            </>
          )}
          <div className="check-section" style={{ marginTop: 10 }}>Checklist</div>
          <table><tbody>{d.results.map((r, i) => (
            <tr key={r.item}><td className="num muted">{i + 1}</td><td>{r.item_text}{r.remark && <div className="muted small">{r.remark}</div>}</td>
              <td><Pill status={r.result === 'pass' ? 'passed' : r.result === 'fail' ? 'failed' : ''}>{r.result === 'na' ? 'N/A' : r.result === 'pass' ? 'Pass' : 'Fail'}</Pill></td></tr>
          ))}</tbody></table>
          {d.remarks && <p>{d.remarks}</p>}
          <Attachments type="inspection" id={d.id} />
        </>
      )}
    </Modal>
  );
}

export function InspectionTable({ rows }) {
  const [viewing, setViewing] = useState(null);
  if (!rows.length) return <Empty>No inspections recorded.</Empty>;
  return (
    <>
      <div className="tablewrap">
        <table>
          <thead><tr><th>Date</th><th>Hub</th><th>Type</th><th>Inspector</th><th>ICTA rep.</th><th className="r">Pass / Fail / N/A</th><th>Outcome</th><th /></tr></thead>
          <tbody>{rows.map((i) => (
            <tr key={i.id}>
              <td className="num small">{i.date}</td><td><Link to={`/hubs/${i.hub}`}>{i.hub_name}</Link></td><td>{i.kind_label}</td>
              <td>{i.inspector_name}</td><td className="small">{i.client_representative || '—'}</td>
              <td className="r num">{i.counts.pass} / {i.counts.fail} / {i.counts.na}</td>
              <td><Pill status={i.outcome}>{i.outcome === 'passed' ? 'Passed' : 'Failed'}</Pill></td>
              <td style={{ whiteSpace: 'nowrap' }}><button className="btn sm" onClick={() => setViewing(i.id)}>View</button>{' '}
                <button className="btn sm" title={i.outcome === 'passed' ? 'Download certificate' : 'Download inspection report'} onClick={() => downloadCertificate(i)}>PDF</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {viewing && <InspectionView id={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}

export default function Inspections() {
  const { user } = useAuth();
  const [form, setForm] = useState(null);
  const [kind, setKind] = useState('');
  const queue = useApi('/inspections/queue/');
  const history = usePaged('/inspections/', { kind }, 25);
  const canInspect = hasRole(user, 'pm', 'inspector');
  const q = queue.data || [];
  const qp = useClientPage(q, 25);
  const counts = useMemo(() => ({
    pre: q.filter((r) => r.next === 'pre_commissioning').length,
    com: q.filter((r) => r.next === 'commissioning').length,
    re: q.filter((r) => r.reinspection).length,
  }), [q]);

  return (
    <>
      <PageHead title="Inspections" sub="Pre-commissioning (civil & optical) and commissioning (active equipment & service). Records are permanent; a failed hub is re-inspected." />
      <div className="section-title" style={{ marginTop: 0 }}>
        <h2>Queue</h2>
        <span className="muted small">{counts.pre} awaiting pre-commissioning · {counts.com} awaiting commissioning · {counts.re} re-inspections</span>
      </div>
      <ErrorBox error={queue.error} />
      {!queue.data ? <Loading /> : q.length === 0 ? <Empty>No hubs are waiting for inspection.</Empty> : (
        <div className="tablewrap" style={{ marginBottom: 14 }}>
          <table>
            <thead><tr><th>Hub</th><th>County</th><th>Subcontractor</th><th>Stage</th><th>Next inspection</th><th /></tr></thead>
            <tbody>{qp.rows.map((r) => (
              <tr key={r.hub}>
                <td><Link to={`/hubs/${r.hub}`}>{r.name}</Link> <span className="mono muted small">{r.code}</span></td>
                <td>{r.county}</td><td>{r.subcontractor || '—'}</td>
                <td><Pill status={r.status}>{r.status_label}</Pill></td>
                <td>{KIND_LABEL[r.next]}{r.reinspection && <> <Pill status="failed">Re-inspection</Pill></>}</td>
                <td>{canInspect && <button className="btn sm pri" onClick={() => setForm({ hubId: r.hub, kind: r.next })}>Start</button>}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pager {...qp.pager} />
      <div className="section-title">
        <h2>History</h2>
        <Select value={kind} onChange={setKind} placeholder="All types" options={[{ value: 'pre_commissioning', label: 'Pre-commissioning' }, { value: 'commissioning', label: 'Commissioning' }]} />
      </div>
      {!history.data ? <Loading /> : <><InspectionTable rows={history.rows} /><Pager {...history.pager} /></>}
      {form && <InspectionForm {...form} onClose={() => setForm(null)} onSaved={() => { setForm(null); queue.reload(); history.reload(); }} />}
    </>
  );
}
