import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, download, useApi, usePaged } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import { ask, confirmDialog, Empty, ErrorBox, fmt, Kpi, Loading, Modal, money, moneyShort, notifyError, PageHead, Pager, Pill, Select, toast, useClientPage } from '../components/ui.jsx';

export function InvoiceView({ id, onClose, onChanged }) {
  const { user } = useAuth();
  const inv = useApi(`/invoices/${id}/`);
  const settings = useApi('/settings/');
  const [err, setErr] = useState('');
  const v = inv.data;
  const S = settings.data;

  const MSG = { submit: ['Invoice submitted to ICTA', 'success'], approve: ['Invoice approved', 'success'], reject: ['Invoice rejected — the hub can be re-invoiced', 'warn'], mark_paid: ['Invoice marked as paid', 'success'] };
  const act = async (action, body) => {
    setErr('');
    try { await api(`/invoices/${id}/${action}/`, { method: 'POST', body }); toast(...MSG[action]); inv.reload(); onChanged?.(); } catch (e) { setErr(e.message); notifyError(e); }
  };
  const submit = async () => { if (await confirmDialog({ title: 'Submit to ICTA?', message: `${v.number} for ${money(v.total)} will be visible to ICTA for approval. It can no longer be changed.`, confirmText: 'Submit' })) act('submit'); };
  const approve = async () => { if (await confirmDialog({ title: 'Approve invoice?', message: `Approve ${v.number} for ${money(v.total)}.`, confirmText: 'Approve' })) act('approve'); };
  const reject = async () => { const reason = await ask({ title: 'Reject invoice', label: 'Reason for rejecting', required: true, multiline: true, confirmText: 'Reject', danger: true }); if (reason) act('reject', { reason }); };
  const pay = async () => { const ref = await ask({ title: 'Record payment', label: 'Payment reference (EFT / cheque no.)', required: true, confirmText: 'Mark paid' }); if (ref) act('mark_paid', { payment_reference: ref }); };

  const buttons = v && (
    <>
      <span className="error" style={{ marginRight: 'auto' }}>{err}</span>
      {v.status === 'draft' && hasRole(user, 'pm', 'finance') && <button className="btn pri" onClick={submit}>Submit to ICTA</button>}
      {v.status === 'submitted' && hasRole(user, 'icta', 'pm') && <><button className="btn danger" onClick={reject}>Reject</button><button className="btn pri" onClick={approve}>Approve</button></>}
      {v.status === 'approved' && hasRole(user, 'pm', 'finance') && <button className="btn pri" onClick={pay}>Mark paid</button>}
      <button className="btn" onClick={() => download(`/invoices/${id}/pdf/`, null, `${v.number}.pdf`).catch(notifyError)}>Download PDF</button>
      <button className="btn" onClick={onClose}>Close</button>
    </>
  );

  return (
    <Modal onClose={onClose} actions={buttons} wide>
      {!v || !S ? <Loading what="invoice" /> : (
        <div className="invoice">
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap' }}>
            <div>
              <div style={{ fontSize: 22, fontWeight: 700 }}>TAX INVOICE</div>
              <div className="mono">{v.number}</div><div>Date: {v.date}</div><div>Status: <b>{v.status_label}</b></div>
            </div>
            <div style={{ textAlign: 'right', whiteSpace: 'pre-line' }}>
              <b>{S.contractor_name}</b>{S.contractor_address ? `\n${S.contractor_address}` : ''}{S.contractor_kra_pin ? `\nKRA PIN ${S.contractor_kra_pin}` : ''}
            </div>
          </div>
          <div style={{ margin: '18px 0', padding: '10px 12px', background: '#f6f6f4', borderRadius: 6 }}>
            <b>Bill to:</b> {S.client_name} — National Fibre Programme<br />
            <b>Hub:</b> {v.hub_name} (<span className="mono">{v.hub_code}</span>), {v.county} County
          </div>
          <table>
            <thead><tr><th>Description</th><th className="r">Qty</th><th>Unit</th><th className="r">Rate (KES)</th><th className="r">Amount (KES)</th></tr></thead>
            <tbody>
              {v.lines.map((l) => <tr key={l.rate_code}><td>{l.description}</td><td className="r num">{fmt(l.quantity, l.unit === 'km' ? 2 : 0)}</td><td>{l.unit}</td><td className="r num">{fmt(l.rate)}</td><td className="r num">{fmt(l.amount)}</td></tr>)}
              <tr><td colSpan={4} className="r">Subtotal</td><td className="r num">{fmt(v.subtotal)}</td></tr>
              <tr><td colSpan={4} className="r">Less retention ({fmt(v.retention_percent)}%)</td><td className="r num">−{fmt(v.retention)}</td></tr>
              <tr><td colSpan={4} className="r">Net works value</td><td className="r num">{fmt(v.net)}</td></tr>
              <tr><td colSpan={4} className="r">VAT ({fmt(v.vat_percent)}%)</td><td className="r num">{fmt(v.vat)}</td></tr>
              <tr><td colSpan={4} className="r"><b>Total payable</b></td><td className="r num"><b>{fmt(v.total)}</b></td></tr>
            </tbody>
          </table>
          <p style={{ fontSize: 12, color: '#555', marginTop: 16 }}>
            Quantities are taken from approved daily build logs (capped at design quantities) and equipment registered as installed, after a passed commissioning inspection.
            {v.approved_at && ` Approved by ${v.approved_by_name} on ${v.approved_at.slice(0, 10)}.`}
            {v.paid_at && ` Paid ${v.paid_at.slice(0, 10)}, ref ${v.payment_reference}.`}
            {v.rejection_reason && ` Rejected: ${v.rejection_reason}`}
          </p>
        </div>
      )}
    </Modal>
  );
}

export default function Invoices() {
  const { user } = useAuth();
  const [status, setStatus] = useState('');
  const [open, setOpen] = useState(null);
  const ready = useApi('/invoices/ready/');
  const list = usePaged('/invoices/', { status }, 25);
  const all = useApi('/invoices/', { page_size: 2000 });
  const canGen = hasRole(user, 'pm', 'finance');
  const invs = all.data?.results || [];
  const total = (s) => invs.filter((i) => i.status === s).reduce((a, i) => a + Number(i.total), 0);
  const count = (s) => invs.filter((i) => i.status === s).length;

  const generate = async (hub) => {
    try { const inv = await api('/invoices/generate/', { method: 'POST', body: { hub } }); toast(`Invoice ${inv.number} created as a draft`); ready.reload(); list.reload(); all.reload(); setOpen(inv.id); } catch (e) { notifyError(e); }
  };
  const refresh = () => { list.reload(); all.reload(); ready.reload(); };
  const readyPage = useClientPage(ready.data, 25);

  return (
    <>
      <PageHead title="Invoices" sub="One invoice per commissioned hub · supply & install rates from the contract rate card · Draft → Submitted → Approved by ICTA → Paid" />
      <div className="grid kpis">
        <Kpi label="Ready to invoice" value={ready.data?.length ?? '…'} unit="hubs" />
        {user.effective_role !== 'icta' && <Kpi label="Draft" value={moneyShort(total('draft'))} foot={`${count('draft')} invoices`} />}
        <Kpi label="Awaiting ICTA approval" value={moneyShort(total('submitted'))} foot={`${count('submitted')} invoices`} />
        <Kpi label="Approved, unpaid" value={moneyShort(total('approved'))} foot={`${count('approved')} invoices`} />
        <Kpi label="Paid" value={moneyShort(total('paid'))} foot={`${count('paid')} invoices`} />
      </div>

      <div className="section-title"><h2>Commissioned hubs not yet invoiced</h2></div>
      <ErrorBox error={ready.error} />
      {!ready.data ? <Loading /> : ready.data.length === 0 ? <Empty>No hubs waiting. Hubs appear here once their commissioning inspection passes.</Empty> : (
        <div className="tablewrap">
          <table>
            <thead><tr><th>Hub</th><th>County</th><th className="r">Built km</th><th className="r">Estimated total</th><th>Checks</th><th /></tr></thead>
            <tbody>{readyPage.rows.map((r) => (
              <tr key={r.hub}>
                <td><Link to={`/hubs/${r.hub}`}>{r.name}</Link> <span className="mono muted small">{r.code}</span></td><td>{r.county}</td>
                <td className="r num">{fmt(r.built_km, 1)}</td><td className="r num">{money(r.estimated_total)}</td>
                <td className="small">{r.problems.length ? <span style={{ color: 'var(--crit)' }}>{r.problems.join(' ')}</span> : <Pill status="passed">Ready</Pill>}</td>
                <td>{canGen && <button className="btn sm pri" disabled={r.problems.length > 0} onClick={() => generate(r.hub)}>Generate</button>}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pager {...readyPage.pager} />

      <div className="section-title">
        <h2>All invoices</h2>
        <Select value={status} onChange={setStatus} placeholder="Any status" options={[['draft', 'Draft'], ['submitted', 'Submitted'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['paid', 'Paid']].map(([v, l]) => ({ value: v, label: l }))} />
      </div>
      {!list.data ? <Loading /> : list.rows.length === 0 ? <Empty>No invoices.</Empty> : (<>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Number</th><th>Date</th><th>Hub</th><th className="r">Total incl. VAT</th><th>Status</th><th /></tr></thead>
            <tbody>{list.rows.map((i) => (
              <tr key={i.id}>
                <td className="mono small">{i.number}</td><td className="num small">{i.date}</td>
                <td><Link to={`/hubs/${i.hub}`}>{i.hub_name}</Link></td>
                <td className="r num">{money(i.total)}</td><td><Pill status={i.status}>{i.status_label}</Pill></td>
                <td style={{ whiteSpace: 'nowrap' }}><button className="btn sm" onClick={() => setOpen(i.id)}>Open</button>{' '}
                  <button className="btn sm" title="Download PDF" onClick={() => download(`/invoices/${i.id}/pdf/`, null, `${i.number}.pdf`).catch(notifyError)}>PDF</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <Pager {...list.pager} />
      </>)}
      {open && <InvoiceView id={open} onClose={() => setOpen(null)} onChanged={refresh} />}
    </>
  );
}
