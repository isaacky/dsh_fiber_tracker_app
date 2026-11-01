import { useState } from 'react';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { toast } from '../components/ui.jsx';

function Brand() {
  return (
    <>
      <h2 style={{ margin: '0 0 4px' }}>Fibre Build Tracker</h2>
      <div className="muted" style={{ marginBottom: 18 }}>ICTA National Fibre Programme</div>
    </>
  );
}

function Forgot({ onBack }) {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      await api('/auth/password/forgot/', { method: 'POST', body: { email } });
      setSent(true);
      toast('If that account exists, a reset link is on its way', 'info');
    } catch (err) { setError(err.status === 429 ? 'Too many attempts — try again in an hour.' : err.message); }
    setBusy(false);
  };
  return (
    <form className="card" onSubmit={submit}>
      <Brand />
      <h3 style={{ marginBottom: 8 }}>Forgot your password?</h3>
      {sent ? (
        <>
          <p>If an account matches <b>{email}</b>, we have emailed a link to reset the password. The link works once and expires after 24 hours.</p>
          <p className="muted small">No email after a few minutes? Check spam, or ask your project manager to send a reset link from Settings.</p>
          <button type="button" className="btn" onClick={onBack}>Back to sign in</button>
        </>
      ) : (
        <div className="form">
          <label>Email address or username<input autoFocus value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
          {error && <div className="error">{error}</div>}
          <button className="btn pri" disabled={busy} style={{ justifyContent: 'center' }}>{busy ? 'Sending…' : 'Email me a reset link'}</button>
          <button type="button" className="linkbtn" onClick={onBack}>Back to sign in</button>
        </div>
      )}
    </form>
  );
}

export default function Login() {
  const { login } = useAuth();
  const [form, setForm] = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await login(form.username, form.password);
      toast('Signed in');
    } catch (err) {
      setError(err.status === 401 ? 'Wrong username or password.' : err.message);
    }
    setBusy(false);
  };

  return (
    <div className="login">
      {forgot ? <Forgot onBack={() => setForgot(false)} /> : (
        <form className="card" onSubmit={submit}>
          <Brand />
          <div className="form">
            <label>Username<input autoFocus autoComplete="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required /></label>
            <label>Password<input type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></label>
            {error && <div className="error">{error}</div>}
            <button className="btn pri" disabled={busy} style={{ justifyContent: 'center' }}>{busy ? 'Signing in…' : 'Sign in'}</button>
            <button type="button" className="linkbtn" onClick={() => setForgot(true)}>Forgot password?</button>
          </div>
        </form>
      )}
    </div>
  );
}
