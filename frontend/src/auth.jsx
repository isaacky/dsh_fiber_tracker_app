import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, getTokens, setTokens } from './api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  const loadMe = useCallback(async () => {
    if (!getTokens()) { setUser(null); setReady(true); return; }
    try { setUser(await api('/auth/me/')); } catch { setTokens(null); setUser(null); }
    setReady(true);
  }, []);

  useEffect(() => {
    loadMe();
    const onLogout = () => setUser(null);
    window.addEventListener('fbt:logout', onLogout);
    return () => window.removeEventListener('fbt:logout', onLogout);
  }, [loadMe]);

  const login = async (username, password) => {
    const t = await api('/auth/token/', { method: 'POST', body: { username, password } });
    setTokens(t);
    setUser(await api('/auth/me/'));
  };
  const logout = () => { setTokens(null); setUser(null); };

  return <AuthContext.Provider value={{ user, ready, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/** role helpers */
export const role = (user) => user?.effective_role;
export const hasRole = (user, ...roles) => roles.includes(role(user));
