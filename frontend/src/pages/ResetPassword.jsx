// Opened from the emailed link: /reset-password?uid=...&token=...
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import { toast } from '../components/ui.jsx';

export default function ResetPassword() {
  const [params] = useSearchParams();
  const [pw, setPw] = useState({ a: '', b: '' });
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const uid = params.get('uid');
  const token = params.get('token');

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    if (pw.a !== pw.b) { setError('The two passwords do not match.'); return; }
    setBusy(true);
    try {
      await api('/auth/password/reset/', { method: 'POST', body: { uid, token, password: pw.a } });
      setDone(true);
      toast('Password changed — you can sign in now');
    } catch (err) { setError(err.message); }
    setBusy(false);
  };

  return (
    <div className="login">
      <form className="card" onSubmit={submit}>
        <h2 style={{ margin: '0 0 4px' }}>Choose a new password</h2>
        <div className="muted" style={{ marginBottom: 18 }}>Fibre Build Tracker</div>
        {!uid || !token ? (
          <p>This link is incomplete. Open the link from the email again, or ask for a new one from the sign-in page.</p>
        ) : done ? (
          <p>Your password has been changed.</p>
        ) : (
          <div className="form">
            <label>New password<input type="password" autoComplete="new-password" autoFocus value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} required minLength={8} /></label>
            <label>Repeat new password<input type="password" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} required minLength={8} /></label>
            <div className="muted small">At least 8 characters; avoid common passwords.</div>
            {error && <div className="error">{error}</div>}
            <button className="btn pri" disabled={busy} style={{ justifyContent: 'center' }}>{busy ? 'Saving…' : 'Set password'}</button>
          </div>
        )}
        <p style={{ marginBottom: 0 }}><Link to="/">Go to sign in</Link></p>
      </form>
    </div>
  );
}
