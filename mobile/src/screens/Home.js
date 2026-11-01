import { Alert, Text, View } from 'react-native';
import { getServer } from '../api';
import { APP_VERSION } from '../config';
import { useApp } from '../context';
import { Badge, Button, C, Card, H, Muted, Row, Screen } from '../ui';
import { ago } from '../util';

function Tile({ title, sub, onPress, tone }) {
  return (
    <Card onPress={onPress} style={{ borderLeftWidth: 5, borderLeftColor: tone || C.accent }}>
      <Text style={{ fontSize: 18, fontWeight: '700', color: C.text }}>{title}</Text>
      {!!sub && <Muted style={{ marginTop: 4, fontSize: 14 }}>{sub}</Muted>}
    </Card>
  );
}

export function SyncBar() {
  const { sync, doSync, nav } = useApp();
  const waiting = (sync.pending || 0) + (sync.photos || 0);
  const tone = sync.online === false ? 'warn' : sync.online ? 'good' : 'muted';
  return (
    <Card style={{ backgroundColor: C.surface }}>
      <Row>
        <Badge tone={tone} text={sync.running ? 'Syncing…' : sync.online === false ? 'Offline' : sync.online ? 'Online' : 'Not synced yet'} />
        <Muted style={{ flex: 1 }}>Last sync {ago(sync.lastSync)}</Muted>
        <Button small title="Sync now" onPress={doSync} busy={sync.running} />
      </Row>
      <Text style={{ marginTop: 8, color: waiting ? C.warn : C.text2, fontSize: 15 }}>
        {waiting ? `${sync.pending || 0} record${sync.pending === 1 ? '' : 's'} and ${sync.photos || 0} photo${sync.photos === 1 ? '' : 's'} waiting to send` : 'Everything has been sent.'}
      </Text>
      {sync.failed > 0 && (
        <Text onPress={() => nav.push('outbox')} style={{ marginTop: 6, color: C.bad, fontWeight: '700' }}>
          {sync.failed} item{sync.failed === 1 ? '' : 's'} could not be sent — tap to fix
        </Text>
      )}
      {!!sync.lastError && <Text style={{ marginTop: 6, color: C.bad }}>{sync.lastError}</Text>}
      {sync.blocked && <Text style={{ marginTop: 6, color: C.bad, fontWeight: '700' }}>This app version is out of date. Install the latest version to keep syncing — your unsent work stays on the phone.</Text>}
    </Card>
  );
}

export default function Home() {
  const { data, user, can, nav, signOut, sync } = useApp();
  const tickets = (data.tickets || []).filter((t) => ['open', 'assigned', 'en_route', 'on_site'].includes(t.status));
  const visits = data.visits || [];
  const overdue = visits.filter((v) => v.due_date < new Date().toISOString().slice(0, 10)).length;
  const queue = data.inspection_queue || [];

  const confirmSignOut = () => {
    const waiting = (sync.pending || 0) + (sync.photos || 0);
    Alert.alert('Sign out?', waiting
      ? `${waiting} item(s) have not been sent yet. They stay on this phone and will be sent the next time ${user.full_name} signs in.`
      : 'You will need to be online to sign in again.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Sign out', style: 'destructive', onPress: signOut },
    ]);
  };

  return (
    <Screen title={`Hello, ${user.first_name || user.username}`} subtitle={`${user.role_label}${user.subcontractor_name ? ` · ${user.subcontractor_name}` : ''}`}>
      <SyncBar />
      {can.log_build && <>
        <Tile title="Record daily build" sub="km by core, materials, skilled/unskilled casuals and staff, GPS and photos" onPress={() => nav.push('log_form')} />
        <Tile title="My build logs" sub="What you recorded, and whether it was approved" onPress={() => nav.push('my_logs')} tone={C.info} />
      </>}
      {can.install_equipment && <Tile title="Install equipment" sub="Scan ONU / OLT / WAC / AP serial numbers as they are installed" onPress={() => nav.push('install_equipment')} tone={C.good} />}
      {can.review_logs && <Tile title="Approve build logs" sub="Logs from crews awaiting your review (needs signal)" onPress={() => nav.push('approvals')} tone={C.warn} />}
      {can.inspect && <Tile title="Inspections" sub={`${queue.length} hub${queue.length === 1 ? '' : 's'} waiting for pre-commissioning or commissioning`} onPress={() => nav.push('inspections')} tone={C.info} />}
      {can.maintenance && <Tile title="My maintenance jobs" sub={`${tickets.length} open ticket${tickets.length === 1 ? '' : 's'} · ${visits.length} preventive visit${visits.length === 1 ? '' : 's'}${overdue ? ` (${overdue} overdue)` : ''}`} onPress={() => nav.push('jobs')} tone={tickets.some((t) => t.priority === 'p1') ? C.bad : C.accent} />}
      <Tile title="Upload queue" sub="Everything saved on this phone and its sending status" onPress={() => nav.push('outbox')} tone={C.muted} />
      <View style={{ marginTop: 16 }}>
        <H>Account</H>
        <Muted>Signed in as {user.username} · {getServer()}</Muted>
        <Muted>Data downloaded {ago(data.fetched_at)} · App {APP_VERSION}</Muted>
        <Button style={{ marginTop: 10 }} kind="danger" title="Sign out" onPress={confirmSignOut} />
      </View>
    </Screen>
  );
}
