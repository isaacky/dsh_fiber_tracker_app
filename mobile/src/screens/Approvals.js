import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Text } from 'react-native';
import { api } from '../api';
import { useApp } from '../context';
import { Badge, Button, C, Card, Muted, Row, Screen } from '../ui';

export default function Approvals() {
  const { user, nav } = useApp();
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    setErr('');
    try { setRows((await api('/logs/?status=submitted&page_size=100&ordering=-date')).results); } catch (e) { setErr(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  return (
    <Screen title="Approve build logs" subtitle="Needs signal" onBack={nav.pop} right={<Button small title="Refresh" onPress={load} />}>
      {!!err && <Text style={{ color: C.bad, marginBottom: 10 }}>{err}</Text>}
      {!rows && !err && <ActivityIndicator color={C.accent} />}
      {rows && rows.length === 0 && <Muted>No logs waiting for approval.</Muted>}
      {(rows || []).map((l) => {
        const mine = l.created_by === user.id;
        return (
          <Card key={l.id} onPress={() => nav.push('log_view', { id: l.id, onDone: load })}>
            <Row><Badge text={mine ? 'Your log — someone else approves' : 'Awaiting approval'} tone={mine ? 'muted' : 'info'} /><Muted>{l.date}</Muted></Row>
            <Text style={{ marginTop: 6, fontSize: 16, fontWeight: '600' }}>{l.hub_name}</Text>
            <Muted>{l.activity_label}{l.core ? ` · ${l.core}-core` : ''} · {l.km} km · {l.casuals_skilled} skilled + {l.casuals_unskilled} unskilled casuals, {l.staff} staff</Muted>
            <Muted>By {l.created_by_name || '—'} · {l.materials.length} material line{l.materials.length === 1 ? '' : 's'}</Muted>
          </Card>
        );
      })}
    </Screen>
  );
}
