import { useCallback, useEffect, useState } from 'react';
import { Alert, Text } from 'react-native';
import { useApp } from '../context';
import * as D from '../db';
import { SyncBar } from './Home';
import { refreshCounts } from '../sync';
import { Badge, Button, C, Card, H, Muted, Row, Screen } from '../ui';
import { when } from '../util';

const STATUS = { pending: ['Waiting', 'warn'], sent: ['Sent', 'good'], failed: ['Not accepted', 'bad'] };
const KIND = { log: 'Build log', inspection: 'Inspection', ticket_move: 'Ticket update', ticket_note: 'Ticket note', ticket_material: 'Ticket material', ticket_swap: 'Equipment swap', equipment_install: 'Equipment installed', visit_complete: 'Preventive visit' };

export default function Outbox() {
  const { user, nav, sync, doSync } = useApp();
  const [rows, setRows] = useState([]);
  const load = useCallback(async () => setRows(await D.listOutbox(user.id, null, 150)), [user.id]);
  useEffect(() => { load(); }, [load, sync.running]);

  const retry = async (o) => { await D.retryOutbox(o.id); await refreshCounts(user.id); await load(); doSync(); };
  const remove = (o) => Alert.alert('Delete this item?', `"${o.label}" will be removed from the phone and never sent.`, [
    { text: 'Cancel', style: 'cancel' },
    { text: 'Delete', style: 'destructive', onPress: async () => { await D.deleteOutbox(o.id); await refreshCounts(user.id); load(); } },
  ]);

  const failed = rows.filter((r) => r.status === 'failed');
  return (
    <Screen title="Upload queue" onBack={nav.pop}>
      <SyncBar />
      {failed.length > 0 && (
        <>
          <H>Not accepted by the server ({failed.length})</H>
          <Muted style={{ marginBottom: 8 }}>Read the reason. Retry after the problem is fixed (for example the hub has now passed pre-commissioning), or delete and record it again.</Muted>
          {failed.map((o) => (
            <Card key={o.id} style={{ borderColor: C.bad }}>
              <Row><Badge text={KIND[o.kind] || o.kind} tone="bad" /><Muted>{when(o.created_at)}</Muted></Row>
              <Text style={{ marginTop: 6, fontSize: 15 }}>{o.label}</Text>
              <Text style={{ color: C.bad, marginTop: 4 }}>{o.error}</Text>
              <Row style={{ marginTop: 8 }}><Button small title="Retry" onPress={() => retry(o)} /><Button small kind="danger" title="Delete" onPress={() => remove(o)} /></Row>
            </Card>
          ))}
        </>
      )}
      <H style={{ marginTop: 10 }}>All items on this phone (last 30 days)</H>
      {rows.length === 0 && <Muted>Nothing recorded yet.</Muted>}
      {rows.filter((r) => r.status !== 'failed').map((o) => (
        <Card key={o.id}>
          <Row><Badge text={STATUS[o.status][0]} tone={STATUS[o.status][1]} /><Muted>{KIND[o.kind] || o.kind} · {when(o.created_at)}</Muted></Row>
          <Text style={{ marginTop: 6 }}>{o.label}</Text>
          {o.status === 'pending' && o.attempts > 0 && <Muted>Tried {o.attempts} time(s): {o.error}</Muted>}
        </Card>
      ))}
    </Screen>
  );
}
