import { useMemo, useState } from 'react';
import { Alert, Linking, Text } from 'react-native';
import Checklist, { checklistProblems } from '../components/Checklist';
import PhotoStrip from '../components/PhotoStrip';
import { useApp } from '../context';
import * as D from '../db';
import { currentLocation } from '../media';
import { Badge, Button, C, Card, H, Input, Muted, Row, Screen, toast } from '../ui';
import { coord, localDate, nowIso, uuid } from '../util';

export default function VisitScreen({ id }) {
  const { data, nav, enqueue, reloadData } = useApp();
  const v = (data.visits || []).find((x) => x.id === id);
  const checklist = useMemo(() => data.checklists.find((c) => c.id === v?.checklist), [data.checklists, v]);
  const items = checklist?.items || [];
  const [answers, setAnswers] = useState({});
  const [remarks, setRemarks] = useState('');
  const [general, setGeneral] = useState([]);
  const [busy, setBusy] = useState(false);

  if (!v) return <Screen title="Preventive visit" onBack={nav.pop}><Muted>This visit is no longer in your list.</Muted></Screen>;
  if (!checklist) return <Screen title={v.plan_name} onBack={nav.pop}><Muted>The checklist for this plan is not on the phone yet — sync and try again.</Muted></Screen>;

  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length;
  const answered = items.filter((i) => answers[i.id]?.result).length;

  const complete = async () => {
    const problem = checklistProblems(items, answers);
    if (problem) return Alert.alert('Not finished', problem);
    setBusy(true);
    const loc = await currentLocation({ timeoutMs: 8000 });
    const client_id = uuid();
    const body = {
      client_id, remarks: remarks.trim(), at: nowIso(), latitude: coord(loc?.latitude), longitude: coord(loc?.longitude),
      results: items.map((i) => ({ item: i.id, result: answers[i.id].result, remark: (answers[i.id].remark || '').trim() })),
    };
    const photos = [];
    items.forEach((i) => (answers[i.id].photos || []).forEach((p) => photos.push({ ...p, client_id: uuid(), target_type: 'visit', target_id: id, item_id: i.id, caption: i.text.slice(0, 190) })));
    general.forEach((p) => photos.push({ ...p, client_id: uuid(), target_type: 'visit', target_id: id, caption: 'General' }));
    await enqueue({ client_id, kind: 'visit_complete', path: `/maintenance/visits/${id}/complete/`, body, label: `${v.plan_name} · ${v.hub_name} · ${fails ? `${fails} issue(s)` : 'all OK'}` }, photos);
    await D.patchBootstrap((d) => ({ ...d, visits: d.visits.filter((x) => x.id !== id) }));
    await reloadData();
    toast(fails ? 'Visit saved — the NOC will get a follow-up ticket for the issues' : 'Visit saved — all OK');
    setBusy(false);
    nav.pop();
  };

  const today = localDate();
  return (
    <Screen title={v.plan_name} subtitle={`${v.hub_name} · ${v.county}`} onBack={nav.pop}
      footer={<Row><Text style={{ flex: 1, color: fails ? C.bad : C.text2 }}>{answered}/{items.length} answered{fails ? ` · ${fails} issue(s)` : ''}</Text><Button kind="primary" title="Complete visit" onPress={complete} busy={busy} style={{ minWidth: 160 }} /></Row>}>
      <Card>
        <Row>
          <Badge text={v.due_date < today ? 'Overdue' : `Due ${v.due_date}`} tone={v.due_date < today ? 'bad' : 'info'} />
          <Muted>{checklist.name} · {items.length} checks</Muted>
        </Row>
        {v.hub_lat ? <Button style={{ marginTop: 10 }} title="🧭  Directions to hub" onPress={() => Linking.openURL(`geo:${v.hub_lat},${v.hub_lng}?q=${v.hub_lat},${v.hub_lng}(${encodeURIComponent(v.hub_name)})`)} /> : null}
      </Card>
      <Row style={{ marginBottom: 8 }}>
        <H style={{ flex: 1, marginBottom: 0 }}>Checklist</H>
        <Button small title="Mark rest as Pass" onPress={() => setAnswers((a) => Object.fromEntries(items.map((i) => [i.id, { ...a[i.id], result: a[i.id]?.result || 'pass' }])))} />
      </Row>
      <Checklist items={items} answers={answers} onChange={setAnswers} />
      <Card style={{ marginTop: 10 }}>
        <H>Remarks & photos</H>
        <Input multiline value={remarks} onChangeText={setRemarks} placeholder="Anything else the NOC should know" />
        <Text style={{ height: 10 }} />
        <PhotoStrip photos={general} onChange={setGeneral} />
      </Card>
      <Muted>Any failed check automatically creates a follow-up ticket for the NOC.</Muted>
    </Screen>
  );
}
