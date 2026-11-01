import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, AppState, BackHandler, View } from 'react-native';
import { loadSession, logout as apiLogout, setOnSessionExpired } from './src/api';
import { SYNC_EVERY_MS } from './src/config';
import { AppContext } from './src/context';
import * as D from './src/db';
import Approvals from './src/screens/Approvals';
import Home from './src/screens/Home';
import InspectionForm from './src/screens/InspectionForm';
import InstallEquipment from './src/screens/InstallEquipment';
import Inspections from './src/screens/Inspections';
import Jobs from './src/screens/Jobs';
import LogForm from './src/screens/LogForm';
import LogView from './src/screens/LogView';
import Login from './src/screens/Login';
import MyLogs from './src/screens/MyLogs';
import Outbox from './src/screens/Outbox';
import TicketScreen from './src/screens/TicketScreen';
import VisitScreen from './src/screens/VisitScreen';
import { refreshCounts, subscribe, syncAll } from './src/sync';
import { C } from './src/ui';

const SCREENS = {
  home: Home, log_form: LogForm, my_logs: MyLogs, approvals: Approvals, log_view: LogView,
  inspections: Inspections, inspection_form: InspectionForm, jobs: Jobs, ticket: TicketScreen, visit: VisitScreen,
  outbox: Outbox, install_equipment: InstallEquipment,
};

export default function App() {
  const [phase, setPhase] = useState('loading'); // loading | login | ready
  const [data, setData] = useState(null);
  const [stack, setStack] = useState([{ name: 'home', params: {} }]);
  const [sync, setSync] = useState({});
  const userId = data?.user?.id;
  const lastSyncSeen = useRef(null);

  const reloadData = useCallback(async () => setData(await D.kvGet('bootstrap')), []);

  useEffect(() => {
    (async () => {
      await D.db();
      const { signedIn } = await loadSession();
      const cached = await D.kvGet('bootstrap');
      if (signedIn && cached?.user) { setData(cached); setPhase('ready'); } else setPhase('login');
    })();
    setOnSessionExpired(() => setPhase('login'));
    return subscribe(setSync);
  }, []);

  // reload cached data whenever a sync finishes
  useEffect(() => {
    if (sync.lastSync && sync.lastSync !== lastSyncSeen.current) { lastSyncSeen.current = sync.lastSync; reloadData(); }
  }, [sync.lastSync, reloadData]);

  const doSync = useCallback(() => (userId ? syncAll(userId) : Promise.resolve()), [userId]);

  // sync on start, when the app comes back to the foreground, and every couple of minutes
  useEffect(() => {
    if (phase !== 'ready' || !userId) return undefined;
    refreshCounts(userId);
    doSync();
    const sub = AppState.addEventListener('change', (st) => st === 'active' && doSync());
    const timer = setInterval(doSync, SYNC_EVERY_MS);
    return () => { sub.remove(); clearInterval(timer); };
  }, [phase, userId, doSync]);

  const nav = useMemo(() => ({
    push: (name, params = {}) => setStack((st) => [...st, { name, params }]),
    pop: () => setStack((st) => (st.length > 1 ? st.slice(0, -1) : st)),
    replace: (name, params = {}) => setStack((st) => [...st.slice(0, -1), { name, params }]),
    home: () => setStack([{ name: 'home', params: {} }]),
  }), []);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (stack.length > 1) { nav.pop(); return true; }
      return false;
    });
    return () => sub.remove();
  }, [stack.length, nav]);

  const signOut = useCallback(async () => {
    await apiLogout();
    setStack([{ name: 'home', params: {} }]);
    setPhase('login');
  }, []);

  const afterLogin = useCallback(async () => {
    await reloadData();
    setStack([{ name: 'home', params: {} }]);
    setPhase('ready');
  }, [reloadData]);

  /** Save an action to the outbox and try to send it straight away. */
  const enqueue = useCallback(async (item, photos = []) => {
    await D.queue(userId, item);
    for (const p of photos) await D.addPhoto(userId, p);
    await refreshCounts(userId);
    doSync();
  }, [userId, doSync]);

  const ctx = useMemo(() => ({ data, user: data?.user, can: data?.can || {}, nav, sync, doSync, reloadData, signOut, enqueue }),
    [data, nav, sync, doSync, reloadData, signOut, enqueue]);

  if (phase === 'loading') {
    return <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: C.bg }}><ActivityIndicator size="large" color={C.accent} /></View>;
  }
  if (phase === 'login' || !data) return <><StatusBar style="light" /><Login onDone={afterLogin} /></>;

  const top = stack[stack.length - 1];
  const Comp = SCREENS[top.name] || Home;
  return (
    <AppContext.Provider value={ctx}>
      <StatusBar style="light" />
      <Comp key={`${top.name}-${stack.length}`} {...top.params} />
    </AppContext.Provider>
  );
}
