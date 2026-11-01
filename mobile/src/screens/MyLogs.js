import { useCallback, useEffect, useState } from 'react';
import { Text } from 'react-native';
import { api } from '../api';
import { useApp } from '../context';
import * as D from '../db';
import { Badge, Button, C, Card, H, Muted, Row, Screen } from '../ui';
import { when } from '../util';

const STATUS = { pending: ['Waiting to send', 'warn'], sent: ['Sent', 'good'], failed: ['Not accepted — fix', 'bad'] };
const REVIEW = { submitted: ['Awaiting approval', 'info'], approved: ['Approved', 'good'], rejected: ['Rejected', 'bad'] };

export default function MyLogs() {
  const { user, nav, sync } = useApp();
  const [local, setLocal] = useState([]);
  const [server, setServer] = useState(null);
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    setLocal(await D.listOutbox(user.id, 'log', 50));
    try {
      const r = await api(`/logs/?created_by=${user.id}&page_size=30`);
      setServer(r.results);
      setErr('');
    } catch (e) { setErr(e.message); }
  }, [user.id]);
  useEffect(() => { load(); }, [load, sync.lastSync]);

  return (
    <Screen title="My build logs" onBack={nav.pop} right={<Button small title="Refresh" onPress={load} />}>
      <H>On this phone</H>
      {local.length === 0 && <Muted>Nothing recorded on this phone yet.</Muted>}
      {local.map((o) => (
        <Card key={o.id} onPress={o.status === 'failed' ? () => nav.push('outbox') : undefined}>
          <Row><Badge text={STATUS[o.status][0]} tone={STATUS[o.status][1]} /><Muted>{when(o.created_at)}</Muted></Row>
          <Text style={{ marginTop: 6, fontSize: 15 }}>{o.label}</Text>
          {!!o.error && <Text style={{ color: C.bad, marginTop: 4 }}>{o.error}</Text>}
        </Card>
      ))}
      <H style={{ marginTop: 16 }}>On the server (latest 30)</H>
      {!!err && <Muted>Can't load right now: {err}</Muted>}
      {server && server.length === 0 && <Muted>No logs yet.</Muted>}
      {(server || []).map((l) => (
        <Card key={l.id} onPress={() => nav.push('log_view', { id: l.id })}>
          <Row><Badge text={REVIEW[l.status]?.[0] || l.status} tone={REVIEW[l.status]?.[1]} /><Muted>{l.date}</Muted></Row>
          <Text style={{ marginTop: 6, fontSize: 15 }}>{l.hub_name} · {l.activity_label} · {l.km} km</Text>
          {!!l.review_note && <Text style={{ color: l.status === 'rejected' ? C.bad : C.text2, marginTop: 4 }}>Note: {l.review_note}</Text>}
        </Card>
      ))}
    </Screen>
  );
}
