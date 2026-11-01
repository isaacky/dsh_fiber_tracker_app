import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, useApi, usePaged } from '../api.js';
import { dateTime, Empty, ErrorBox, Loading, notifyError, PageHead, Pager, toast } from '../components/ui.jsx';

export const UNREAD_EVENT = 'fbt:notifications-changed';
const changed = () => window.dispatchEvent(new Event(UNREAD_EVENT));

function Inbox() {
  const nav = useNavigate();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const list = usePaged('/notifications/', unreadOnly ? { unread: 1 } : {}, 25);
  const [open, setOpen] = useState(null);

  const markRead = async (n) => {
    if (n.read_at) return;
    try { await api(`/notifications/${n.id}/read/`, { method: 'POST' }); list.reload(); changed(); } catch (e) { notifyError(e); }
  };
  const readAll = async () => {
    try { const r = await api('/notifications/read_all/', { method: 'POST' }); toast(`${r.marked} marked as read`, 'info'); list.reload(); changed(); } catch (e) { notifyError(e); }
  };

  return (
    <div className="card">
      <div className="row">
        <h3>Inbox</h3><span className="spacer" />
        <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />Unread only</label>
        <button className="btn sm" onClick={readAll}>Mark all as read</button>
      </div>
      <ErrorBox error={list.error} />
      {!list.data ? <Loading /> : !list.rows.length ? <Empty>{unreadOnly ? 'Nothing unread.' : 'No notifications yet.'}</Empty> : (
        <div className="notif-list">
          {list.rows.map((n) => (
            <div key={n.id} className={`notif ${n.read_at ? '' : 'unread'}`}>
              <button className="notif-main" onClick={() => { setOpen(open === n.id ? null : n.id); markRead(n); }} aria-expanded={open === n.id}>
                <span className="dot" aria-hidden="true" />
                <span className="notif-text"><b>{n.title}</b><span className="muted small">{n.event_label} · {dateTime(n.created_at)}</span></span>
              </button>
              {open === n.id && (
                <div className="notif-body">
                  <div style={{ whiteSpace: 'pre-line' }}>{n.body || n.title}</div>
                  {n.link && <button className="btn sm pri" style={{ marginTop: 10 }} onClick={() => nav(n.link)}>Open</button>}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <Pager {...list.pager} />
    </div>
  );
}

function Preferences() {
  const prefs = useApi('/notifications/preferences/');
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState(null);
  useEffect(() => { if (prefs.data) setF(prefs.data); }, [prefs.data]);

  const setEvent = (code, k, v) => setF((x) => ({ ...x, events: x.events.map((e) => (e.event === code ? { ...e, [k]: v } : e)) }));
  const save = async () => {
    setBusy(true);
    try {
      const r = await api('/notifications/preferences/', { method: 'PUT', body: { email: f.email, phone: f.phone, events: f.events } });
      setF(r); toast('Notification settings saved');
    } catch (e) { notifyError(e); }
    setBusy(false);
  };
  const sendTest = async () => {
    setTest({ busy: true });
    try { setTest(await api('/notifications/test/', { method: 'POST' })); changed(); } catch (e) { notifyError(e); setTest(null); }
  };

  if (!f) return <div className="card"><ErrorBox error={prefs.error} /><Loading /></div>;
  const smsOff = f.sms_backend === 'disabled';
  return (
    <div className="card">
      <h3>How you are notified</h3>
      <div className="hint">Everything appears here in the app. Choose which messages also come by email or SMS.</div>
      <div className="form" style={{ marginTop: 10 }}>
        <label>Email<input type="email" value={f.email || ''} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="you@company.co.ke" /></label>
        <label>Mobile number for SMS<input value={f.phone || ''} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="0712 345 678" /></label>
      </div>
      {f.sms_backend === 'console' && <div className="banner" style={{ marginTop: 10 }}>SMS sending isn't connected yet. Messages are written to the server log instead of being sent. See "Turning on SMS" in the README.</div>}
      {smsOff && <div className="banner warn" style={{ marginTop: 10 }}>SMS is switched off on this server.</div>}
      {f.quiet_hours && <div className="muted small" style={{ marginTop: 8 }}>SMS quiet hours {f.quiet_hours}: non-urgent SMS wait until the morning. Urgent ones (faults, SLA warnings, jobs assigned to you) are sent at any time.</div>}
      <div className="tablewrap" style={{ marginTop: 10 }}>
        <table>
          <thead><tr><th>Message</th><th className="c">Email</th><th className="c">SMS</th></tr></thead>
          <tbody>{f.events.map((e) => (
            <tr key={e.event}>
              <td>{e.label}{e.urgent && <span className="pill crit" style={{ marginLeft: 8 }}>urgent</span>}</td>
              <td className="c"><input type="checkbox" aria-label={`Email: ${e.label}`} checked={e.email} disabled={!f.email} onChange={(x) => setEvent(e.event, 'email', x.target.checked)} /></td>
              <td className="c"><input type="checkbox" aria-label={`SMS: ${e.label}`} checked={e.sms} disabled={smsOff || !f.phone} onChange={(x) => setEvent(e.event, 'sms', x.target.checked)} /></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {(!f.email || !f.phone) && <div className="muted small" style={{ marginTop: 6 }}>Add {!f.email ? 'an email address' : ''}{!f.email && !f.phone ? ' and ' : ''}{!f.phone ? 'a mobile number' : ''} above to choose those channels.</div>}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn pri" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save'}</button>
        <button className="btn" onClick={sendTest} disabled={test?.busy}>{test?.busy ? 'Sending…' : 'Send me a test message'}</button>
      </div>
      {test?.deliveries && (
        <ul className="small" style={{ marginTop: 10 }}>
          {test.deliveries.map((d, i) => (
            <li key={i}><b>{d.channel === 'sms' ? 'SMS' : 'Email'}</b> {d.to && <span className="mono">{d.to}</span>}: {d.status === 'sent' ? '✓ sent' : d.status}{d.error ? ` — ${d.error}` : ''}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Notifications() {
  return (
    <>
      <PageHead title="Notifications" sub="Approvals, inspections, invoices and fault tickets that need your attention" />
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))', alignItems: 'start' }}>
        <Inbox />
        <Preferences />
      </div>
    </>
  );
}
