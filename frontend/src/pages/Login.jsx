import { useState } from 'react';
import { useAuth } from '../auth.jsx';

export default function Login() {
  const { login } = useAuth();
  const [form, setForm] = useState({ username: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try { await login(form.username, form.password); } catch (err) {
      setError(err.status === 401 ? 'Wrong username or password.' : err.message);
    }
    setBusy(false);
  };

  return (
    <div className="login">
      <form className="card" onSubmit={submit}>
        <h2 style={{ margin: '0 0 4px' }}>Fibre Build Tracker</h2>
        <div className="muted" style={{ marginBottom: 18 }}>ICTA National Fibre Programme</div>
        <div className="form">
          <label>Username<input autoFocus value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required /></label>
          <label>Password<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></label>
          {error && <div className="error">{error}</div>}
          <button className="btn pri" disabled={busy} style={{ justifyContent: 'center' }}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </div>
      </form>
    </div>
  );
}
