import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { Empty, ErrorBox, fmt, Kpi, Loading, Modal, moneyShort, notifyError, PageHead, Pager, SearchSelect, Select, toast, today, useClientPage } from '../components/ui.jsx';
import { useHubOptions } from './Logs.jsx';

function IssueForm({ onClose, onSaved }) {
  const mats = useApi('/materials/');
  const subs = useApi('/subcontractors/');
  const hubOptions = useHubOptions();
  const matOptions = useMemo(() => (mats.data || []).map((m) => ({ value: m.id, label: m.name, sub: `${m.code} · ${m.unit}` })), [mats.data]);
  const [f, setF] = useState({ date: today(), reference: '', material: '', quantity: '', subcontractor: '', hub: '', notes: '' });
  const [err, setErr] = useState('');
  const save = async () => {
    try {
      await api('/stock-issues/', { method: 'POST', body: { ...f, subcontractor: f.subcontractor || null, hub: f.hub || null } });
      toast(`Stock issue ${f.reference} recorded`); onSaved();
    } catch (e) { setErr(e.message); notifyError(e); }
  };
  return (
    <Modal title="Record stock issue" onClose={onClose}
      actions={<><span className="error" style={{ marginRight: 'auto' }}>{err}</span><button className="btn" onClick={onClose}>Cancel</button><button className="btn pri" onClick={save}>Save</button></>}>
      <div className="banner">Normally issues come from SAP goods-issue exports via <Link to="/imports">Data imports</Link>. Use this form for one-off corrections.</div>
      <div className="form">
        <label>Date<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label>SAP document / voucher no.<input value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} /></label>
        <label>Material<SearchSelect value={f.material} onChange={(v) => setF({ ...f, material: v })} options={matOptions} placeholder="Type material or SAP number…" /></label>
        <label>Quantity<input type="number" min="0" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} /></label>
        <label>Issued to subcontractor<Select value={f.subcontractor} onChange={(v) => setF({ ...f, subcontractor: v })} placeholder="—" options={(subs.data || []).map((s) => ({ value: s.id, label: s.name }))} /></label>
        <label>For hub (optional)<SearchSelect value={f.hub} onChange={(v) => setF({ ...f, hub: v })} options={hubOptions} placeholder="Type hub name…" /></label>
      </div>
    </Modal>
  );
}

export default function Materials() {
  const { user } = useAuth();
  const [sub, setSub] = useState('');
  const [adding, setAdding] = useState(false);
  const isSub = user.effective_role === 'subcontractor';
  const subs = useApi(isSub ? null : '/subcontractors/');
  const ledger = useApi('/materials/ledger/', { subcontractor: sub });
  const issues = usePaged(hasRole(user, 'pm', 'finance', 'supervisor', 'subcontractor') ? '/stock-issues/' : null, { subcontractor: sub }, 25);
  const cost = user.can_see_costs;
  const rows = ledger.data || [];
  const low = rows.filter((r) => r.issued > 0 && r.balance / r.issued < 0.1);
  const ledgerPage = useClientPage(rows, 25, sub);

  return (
    <>
      <PageHead title="Materials" sub="Issued from stores (SAP) vs used on site (daily logs)">
        {!isSub && <Select value={sub} onChange={setSub} placeholder="All subcontractors" options={(subs.data || []).map((s) => ({ value: s.id, label: s.name }))} />}
        {hasRole(user, 'pm', 'finance') && <Link className="btn" to="/imports">Import from SAP (CSV)</Link>}
        {hasRole(user, 'pm') && <button className="btn pri" onClick={() => setAdding(true)}>+ Stock issue</button>}
      </PageHead>
      <ErrorBox error={ledger.error} />
      {!ledger.data ? <Loading what="materials" /> : (
        <>
          {cost && (
            <div className="grid kpis" style={{ marginBottom: 14 }}>
              <Kpi label="Value of materials used" value={moneyShort(rows.reduce((s, r) => s + (r.consumed_value || 0), 0))} />
              <Kpi label="Value held by subcontractors" value={moneyShort(rows.reduce((s, r) => s + Math.max(0, r.balance_value || 0), 0))} foot="Issued but not yet reported as used" />
              <Kpi label="Low-balance items" value={low.length} foot="Under 10% of issued quantity left" />
            </div>
          )}
          {!cost && low.length > 0 && <div className="banner warn">{low.length} item(s) are below 10% of the issued quantity: {low.map((r) => r.name).join(', ')}.</div>}
          <div className="tablewrap">
            <table>
              <thead><tr><th>SAP no.</th><th>Material</th><th>Unit</th><th className="r">Issued</th><th className="r">Used</th><th className="r">Balance</th><th className="r">Used %</th>
                {cost && <><th className="r">Unit cost</th><th className="r">Value used</th></>}</tr></thead>
              <tbody>
                {ledgerPage.rows.map((r) => (
                  <tr key={r.material}>
                    <td className="mono small">{r.code}</td><td>{r.name}</td><td>{r.unit}</td>
                    <td className="r num">{fmt(r.issued)}</td><td className="r num">{fmt(r.consumed)}</td>
                    <td className="r num" style={r.balance < 0 ? { color: 'var(--crit)' } : undefined}>{fmt(r.balance)}</td>
                    <td className="r num">{r.used_pct === null ? '—' : `${fmt(r.used_pct, 0)}%`}</td>
                    {cost && <><td className="r num">{fmt(r.unit_cost, 2)}</td><td className="r num">{fmt(r.consumed_value)}</td></>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager {...ledgerPage.pager} />
          <p className="muted small">A negative balance means more was reported used than was issued — check the logs or a missing SAP issue.</p>
        </>
      )}
      {issues.data && (
        <>
          <div className="section-title"><h2>Stock issues</h2></div>
          {issues.rows.length === 0 ? <Empty>No stock issues yet.</Empty> : (
            <><div className="tablewrap">
              <table>
                <thead><tr><th>Date</th><th>Reference</th><th>Material</th><th className="r">Quantity</th><th>Subcontractor</th><th>Hub</th><th>Source</th></tr></thead>
                <tbody>{issues.rows.map((i) => (
                  <tr key={i.id}><td className="num small">{i.date}</td><td className="mono small">{i.reference}</td><td>{i.material_name}</td>
                    <td className="r num">{fmt(i.quantity)} {i.unit}</td><td>{i.subcontractor_name || '—'}</td><td className="mono small">{i.hub_code || '—'}</td><td className="small">{i.source}</td></tr>
                ))}</tbody>
              </table>
            </div><Pager {...issues.pager} /></>
          )}
        </>
      )}
      {adding && <IssueForm onClose={() => setAdding(false)} onSaved={() => { setAdding(false); ledger.reload(); issues.reload(); }} />}
    </>
  );
}
