import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, download, useApi, usePaged } from '../api.js';
import Attachments from '../components/Attachments.jsx';
import { hasRole, useAuth } from '../auth.jsx';
import { Empty, ErrorBox, Loading, Modal, notifyError, PageHead, Pager, Pill, Select, toast, today, useClientPage } from '../components/ui.jsx';

const KIND_LABEL = { pre_commissioning: 'Pre-commissioning', commissioning: 'Commissioning' };

export function InspectionForm({ hubId, kind, onClose, onSaved }) {
  const { user } = useAuth();
  const templates = useApi('/checklists/', { kind, active: true });
  const template = templates.data?.[0];
  const [answers, setAnswers] = useState({});
  const [f, setF] = useState({ date: today(), inspector_name: user.full_name, client_representative: '', remarks: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const items = template?.items || [];
  const answered = items.filter((i) => answers[i.id]?.result).length;
  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length;
  const setA = (id, k, v) => setAnswers((a) => ({ ...a, [id]: { ...a[id], [k]: v } }));
  const allPass = () => setAnswers(Object.fromEntries(items.map((i) => [i.id, { ...answers[i.id], result: answers[i.id]?.result || 'pass' }])));

  const submit = async () => {
    setBusy(true); setErr('');
    try {
      const r = await api('/inspections/', {
        method: 'POST',
        body: { hub: hubId, kind, ...f, results: items.map((i) => ({ item: i.id, result: answers[i.id]?.result, remark: answers[i.id]?.remark || '' })) },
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
        <span className="muted small" style={{ marginRight: 'auto' }}>{answered}/{items.length} answered · {fails} fail{fails === 1 ? '' : 's'} → {fails ? 'will FAIL' : answered === items.length ? 'will PASS' : 'incomplete'}</span>
        <span className="error">{err}</span>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn pri" disabled={busy || answered < items.length} onClick={submit}>Submit inspection</button>
      </>}>
      <div className="form">
        <label>Date<input type="date" value={f.date} max={today()} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label>Inspector<input value={f.inspector_name} onChange={(e) => setF({ ...f, inspector_name: e.target.value })} /></label>
        <label>ICTA representative<input value={f.client_representative} onChange={(e) => setF({ ...f, client_representative: e.target.value })} placeholder="Name of ICTA witness" /></label>
      </div>
      {!template ? <Loading what="checklist" /> : (
        <>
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
