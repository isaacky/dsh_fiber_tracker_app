import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import Attachments from '../components/Attachments.jsx';
import {
  ask, dateTime, Empty, ErrorBox, Loading, Modal, notifyError, PageHead, Pager, Pill, Select, shortDate, toast,
} from '../components/ui.jsx';
import { useRegions } from './Hubs.jsx';
import { useMaintChoices } from './Maintenance.jsx';

const ADMIN = ['pm', 'noc'];

function PlanForm({ plan, onClose, onSaved }) {
  const lists = useApi('/checklists/', { kind: 'preventive', active: true });
  const regions = useRegions('admin');
  const [f, setF] = useState(plan || { name: '', description: '', checklist: '', frequency_days: 90, admin_region: '', active: true });
  const [err, setErr] = useState('');
  const save = async () => {
    try {
      await api(plan ? `/maintenance/plans/${plan.id}/` : '/maintenance/plans/', { method: plan ? 'PATCH' : 'POST', body: { ...f, admin_region: f.admin_region || null } });
      toast(`Plan "${f.name}" saved`); onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  return (
    <Modal title={plan ? `Edit ${plan.name}` : 'New preventive plan'} onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save plan</button></>}>
      <div className="form">
        <label className="full">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Quarterly hub site visit" /></label>
        <label>Checklist<Select value={f.checklist} onChange={(v) => setF({ ...f, checklist: v })} placeholder="Choose…" options={(lists.data || []).map((c) => ({ value: c.id, label: `${c.name} (${c.items.length} items)` }))} /></label>
        <label>Every (days)<input type="number" min="1" value={f.frequency_days} onChange={(e) => setF({ ...f, frequency_days: e.target.value })} /></label>
        <label>Only hubs in ICTA region<Select value={f.admin_region || ''} onChange={(v) => setF({ ...f, admin_region: v })} placeholder="All commissioned hubs" options={regions} /></label>
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} /> Active</label>
        <label className="full">Description<textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
      </div>
      <p className="muted small">Visits are scheduled for every commissioned hub. Checklists are edited in the admin site (Quality → Checklist templates, type “Preventive maintenance”).</p>
    </Modal>
  );
}

export function VisitForm({ id, onClose, onSaved }) {
  const v = useApi(`/maintenance/visits/${id}/`);
  const lists = useApi('/checklists/', { kind: 'preventive' });
  const [answers, setAnswers] = useState({});
  const [remarks, setRemarks] = useState('');
  const [err, setErr] = useState('');
  const d = v.data;
  const items = (lists.data || []).find((c) => c.id === d?.checklist)?.items || [];
  const answered = items.filter((i) => answers[i.id]?.result).length;
  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length;
  const setA = (i, k, val) => setAnswers((a) => ({ ...a, [i]: { ...a[i], [k]: val } }));
  const submit = async () => {
    setErr('');
    try {
      const r = await api(`/maintenance/visits/${id}/complete/`, { method: 'POST', body: { remarks, results: items.map((i) => ({ item: i.id, ...answers[i.id] })) } });
      toast(r.outcome === 'issues' ? `Visit completed — follow-up ticket ${r.follow_up_number} raised` : 'Visit completed — all OK', r.outcome === 'issues' ? 'warn' : 'success', 6000);
      onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  if (d && d.status !== 'scheduled') {
    return (
      <Modal title={`${d.plan_name} — ${d.hub_name}`} onClose={onClose} wide actions={<button className="btn" onClick={onClose}>Close</button>}>
        <div className="row" style={{ marginBottom: 10 }}>
          <Pill status={d.status === 'done' ? (d.outcome === 'issues' ? 'failed' : 'passed') : ''}>{d.status === 'done' ? (d.outcome === 'issues' ? 'Issues found' : 'All OK') : d.status_label}</Pill>
          <span className="small">{dateTime(d.completed_at)} · {d.completed_by_name}</span>
          {d.follow_up_number && <Link to={`/maintenance?ticket=${d.follow_up}&view=all`} onClick={onClose}>Follow-up {d.follow_up_number}</Link>}
        </div>
        <table><tbody>{d.results.map((r, i) => (
          <tr key={r.item}><td className="num muted">{i + 1}</td><td>{r.item_text}{r.remark && <div className="muted small">{r.remark}</div>}</td>
            <td><Pill status={r.result === 'pass' ? 'passed' : r.result === 'fail' ? 'failed' : ''}>{r.result === 'na' ? 'N/A' : r.result === 'pass' ? 'Pass' : 'Fail'}</Pill></td></tr>
        ))}</tbody></table>
        {d.remarks && <p>{d.remarks}</p>}
        <Attachments type="visit" id={d.id} />
      </Modal>
    );
  }
  let section = null;
  return (
    <Modal title={d ? `${d.plan_name} — ${d.hub_name}` : 'Visit'} onClose={onClose} wide
      actions={<><span className="muted small" style={{ marginRight: 'auto' }}>{answered}/{items.length} answered · {fails} issue{fails === 1 ? '' : 's'}</span><span className="error">{err}</span>
        <button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" disabled={!items.length || answered < items.length} onClick={submit}>Complete visit</button></>}>
      {!d || !lists.data ? <Loading /> : (
        <>
          <div className="row"><span className="muted small">Due {shortDate(d.due_date)} · {d.county}</span><span className="spacer" />
            <button className="btn sm" onClick={() => setAnswers(Object.fromEntries(items.map((i) => [i.id, { ...answers[i.id], result: answers[i.id]?.result || 'pass' }])))}>Mark unanswered as Pass</button></div>
          {items.map((it, n) => {
            const a = answers[it.id] || {};
            const head = it.section && it.section !== section ? <div className="check-section">{(section = it.section)}</div> : null;
            return (
              <div key={it.id}>{head}
                <div className="check-item">
                  <div>{n + 1}. {it.text}</div>
                  <div className="opts">{[['pass', 'Pass'], ['fail', 'Fail'], ['na', 'N/A']].map(([val, l]) => (
                    <label key={val} className={a.result === val ? `on-${val}` : ''}><input type="radio" checked={a.result === val} onChange={() => setA(it.id, 'result', val)} />{l}</label>
                  ))}</div>
                  {(a.result === 'fail' || a.remark) && <input className="rem" placeholder="Remark (required for a fail)" value={a.remark || ''} onChange={(e) => setA(it.id, 'remark', e.target.value)} />}
                </div>
              </div>
            );
          })}
          <label className="form" style={{ marginTop: 12 }}><span className="small">General remarks</span><textarea value={remarks} onChange={(e) => setRemarks(e.target.value)} /></label>
          <p className="muted small">Any failed item automatically raises a P4 follow-up ticket for the NOC.</p>
        </>
      )}
    </Modal>
  );
}

export default function Preventive() {
  const { user } = useAuth();
  const isAdmin = hasRole(user, ...ADMIN);
  const [params, setParams] = useSearchParams();
  const p = Object.fromEntries(params.entries());
  const setP = (k, v) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); setParams(n, { replace: true }); };
  const plans = useApi('/maintenance/plans/');
  const choices = useMaintChoices();
  const regions = useRegions('admin');
  const [modal, setModal] = useState(null);
  const status = p.status ?? 'scheduled';
  const visits = usePaged('/maintenance/visits/', { status: status === 'overdue' ? 'scheduled' : status, overdue: status === 'overdue' ? 'true' : '', plan: p.plan, admin_region: p.admin_region }, 25);
  const planOptions = useMemo(() => (plans.data || []).map((x) => ({ value: x.id, label: x.name })), [plans.data]);

  const generate = async () => {
    try { const r = await api('/maintenance/plans/generate/', { method: 'POST', body: { horizon_days: 30 } }); toast(r.created ? `${r.created} visit${r.created === 1 ? '' : 's'} scheduled for the next 30 days` : 'Nothing new to schedule — all due visits already exist', r.created ? 'success' : 'info'); visits.reload(); } catch (e) { notifyError(e); }
  };
  const assign = async (v, uid) => {
    try { await api(`/maintenance/visits/${v.id}/`, { method: 'PATCH', body: { assigned_to: uid || null } }); toast('Visit assigned'); visits.reload(); } catch (e) { notifyError(e); }
  };
  const cancel = async (v) => {
    const reason = await ask({ title: 'Cancel visit', message: `${v.plan_name} at ${v.hub_name}, due ${shortDate(v.due_date)}`, label: 'Reason', required: true, confirmText: 'Cancel visit', danger: true });
    if (!reason) return;
    try { await api(`/maintenance/visits/${v.id}/cancel/`, { method: 'POST', body: { reason } }); toast('Visit cancelled', 'warn'); visits.reload(); } catch (e) { notifyError(e); }
  };

  return (
    <>
      <PageHead title="Preventive maintenance" sub="Recurring checks on commissioned hubs and routes. Visits are scheduled automatically from each plan's frequency.">
        {isAdmin && <button className="btn" onClick={generate}>Schedule due visits</button>}
        {isAdmin && <button className="btn pri" onClick={() => setModal({ plan: null })}>+ New plan</button>}
      </PageHead>
      <ErrorBox error={plans.error} />
      {plans.data && (
        <div className="tablewrap" style={{ marginBottom: 16 }}>
          <table>
            <thead><tr><th>Plan</th><th>Checklist</th><th className="r">Every</th><th>Hubs</th><th>Active</th><th /></tr></thead>
            <tbody>{plans.data.map((x) => (
              <tr key={x.id}><td>{x.name}<div className="muted small">{x.description}</div></td><td>{x.checklist_name} <span className="muted small">({x.items} items)</span></td>
                <td className="r num">{x.frequency_days} days</td><td className="small">{x.admin_region_name || 'All commissioned hubs'}</td><td>{x.active ? 'Yes' : 'No'}</td>
                <td>{isAdmin && <button className="btn sm" onClick={() => setModal({ plan: x })}>Edit</button>}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <div className="filters">
        <div className="seg">
          {[['scheduled', 'Scheduled'], ['overdue', 'Overdue'], ['done', 'Done'], ['cancelled', 'Cancelled']].map(([k, l]) => <button key={k} className={status === k ? 'on' : ''} onClick={() => setP('status', k)}>{l}</button>)}
        </div>
        <Select value={p.plan} onChange={(v) => setP('plan', v)} placeholder="All plans" options={planOptions} />
        <Select value={p.admin_region} onChange={(v) => setP('admin_region', v)} placeholder="All ICTA regions" options={regions} />
      </div>
      <ErrorBox error={visits.error} />
      {!visits.data ? <Loading what="visits" /> : visits.rows.length === 0 ? <Empty>No visits here. {isAdmin && status === 'scheduled' && 'Use “Schedule due visits” to create them for commissioned hubs.'}</Empty> : (
        <>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Due</th><th>Plan</th><th>Hub</th><th>Assigned to</th><th>Status</th><th /></tr></thead>
              <tbody>{visits.rows.map((v) => (
                <tr key={v.id}>
                  <td className="num small">{v.due_date}{v.overdue && <div><span className="pill crit">Overdue</span></div>}</td>
                  <td>{v.plan_name}</td>
                  <td><Link to={`/hubs/${v.hub}`}>{v.hub_name}</Link><div className="muted small">{v.county}</div></td>
                  <td>{isAdmin && v.status === 'scheduled'
                    ? <Select value={v.assigned_to || ''} onChange={(uid) => assign(v, uid)} placeholder="Unassigned" options={choices.assignees} style={{ padding: '3px 6px' }} />
                    : <span className="small">{v.assigned_to_name || '—'}</span>}</td>
                  <td>{v.status === 'done' ? <Pill status={v.outcome === 'issues' ? 'failed' : 'passed'}>{v.outcome === 'issues' ? 'Issues found' : 'All OK'}</Pill> : <Pill status={v.status === 'cancelled' ? '' : 'submitted'}>{v.status_label}</Pill>}
                    {v.follow_up_number && <div className="small"><Link to={`/maintenance?ticket=${v.follow_up}&view=all`}>{v.follow_up_number}</Link></div>}</td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    {v.status === 'scheduled' && (isAdmin || v.assigned_to === user.id || !v.assigned_to) && <button className="btn sm pri" onClick={() => setModal({ visit: v.id })}>Do checklist</button>}{' '}
                    {v.status !== 'scheduled' && <button className="btn sm" onClick={() => setModal({ visit: v.id })}>View</button>}{' '}
                    {isAdmin && v.status === 'scheduled' && <button className="btn sm danger" onClick={() => cancel(v)}>Cancel</button>}
                  </td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <Pager {...visits.pager} />
        </>
      )}
      {modal && 'plan' in modal && <PlanForm plan={modal.plan} onClose={() => setModal(null)} onSaved={() => { setModal(null); plans.reload(); }} />}
      {modal?.visit && <VisitForm id={modal.visit} onClose={() => setModal(null)} onSaved={() => { setModal(null); visits.reload(); }} />}
    </>
  );
}

