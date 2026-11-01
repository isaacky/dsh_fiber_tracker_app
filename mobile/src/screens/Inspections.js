import { useMemo } from 'react';
import { Text } from 'react-native';
import { useApp } from '../context';
import { Badge, Card, H, Muted, Row, Screen, SearchPicker } from '../ui';

const KIND = { pre_commissioning: 'Pre-commissioning', commissioning: 'Commissioning' };

export default function Inspections() {
  const { data, nav } = useApp();
  const hubs = useMemo(() => Object.fromEntries(data.hubs.map((h) => [h.id, h])), [data.hubs]);
  const queue = data.inspection_queue || [];
  const builtOrPre = data.hubs.filter((h) => ['built', 'pre_commissioned'].includes(h.status));
  return (
    <Screen title="Inspections" subtitle="Works offline — results are sent when there is signal" onBack={nav.pop}>
      <H>Waiting for inspection</H>
      {queue.length === 0 && <Muted>No hubs are waiting. Hubs appear here when the build is 100% complete.</Muted>}
      {queue.map((q) => {
        const h = hubs[q.hub];
        if (!h) return null;
        return (
          <Card key={`${q.hub}-${q.next}`} onPress={() => nav.push('inspection_form', { hubId: h.id, kind: q.next })}>
            <Row><Badge text={KIND[q.next]} tone={q.next === 'commissioning' ? 'good' : 'info'} /><Muted>{h.county}</Muted></Row>
            <Text style={{ fontSize: 17, fontWeight: '600', marginTop: 6 }}>{h.name}</Text>
            <Muted>{h.code} · {h.status_label}</Muted>
          </Card>
        );
      })}
      {builtOrPre.length > 0 && (
        <>
          <H style={{ marginTop: 14 }}>Start for another hub</H>
          <SearchPicker title="Choose hub" value={null} placeholder="Search hubs…" options={builtOrPre.map((h) => ({ value: h.id, label: h.name, sub: h.status_label }))}
            onChange={(id) => nav.push('inspection_form', { hubId: id, kind: hubs[id].status === 'built' ? 'pre_commissioning' : 'commissioning' })} />
        </>
      )}
    </Screen>
  );
}
