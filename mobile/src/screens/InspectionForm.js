import { useMemo, useState } from 'react';
import { Alert, Text, View } from 'react-native';
import Checklist, { checklistProblems } from '../components/Checklist';
import PhotoStrip from '../components/PhotoStrip';
import SignatureModal from '../components/SignatureModal';
import { useApp } from '../context';
import { currentLocation } from '../media';
import { Badge, Button, C, Card, Field, H, Input, Muted, Row, Screen, toast } from '../ui';
import { localDate, uuid } from '../util';

const KIND = { pre_commissioning: 'Pre-commissioning', commissioning: 'Commissioning' };

export default function InspectionForm({ hubId, kind }) {
  const { data, user, nav, enqueue } = useApp();
  const hub = data.hubs.find((h) => h.id === hubId);
  const template = useMemo(() => data.checklists.filter((c) => c.kind === kind).sort((a, b) => b.version - a.version)[0], [data.checklists, kind]);
  const items = template?.items || [];
  const [answers, setAnswers] = useState({});
  const [f, setF] = useState({ inspector_name: user.full_name, client_representative: '', remarks: '' });
  const [general, setGeneral] = useState([]);
  const [sig, setSig] = useState({ inspector: null, icta: null });
  const [signing, setSigning] = useState(null);
  const [busy, setBusy] = useState(false);
  const answered = items.filter((i) => answers[i.id]?.result).length;
  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length;

  const markRestPass = () => setAnswers((a) => Object.fromEntries(items.map((i) => [i.id, { ...a[i.id], result: a[i.id]?.result || 'pass' }])));

  const submit = async () => {
    const problem = checklistProblems(items, answers);
    if (problem) return Alert.alert('Not finished', problem);
    if (!sig.inspector) return Alert.alert('Signature needed', 'The inspector must sign.');
    const go = async () => {
      setBusy(true);
      const client_id = uuid();
      const loc = await currentLocation({ timeoutMs: 5000 });
      const body = {
        client_id, hub: hubId, kind, date: localDate(), inspector_name: f.inspector_name.trim(),
        client_representative: f.client_representative.trim(), remarks: f.remarks.trim(),
        results: items.map((i) => ({ item: i.id, result: answers[i.id].result, remark: (answers[i.id].remark || '').trim() })),
      };
      const photos = [];
      items.forEach((i) => (answers[i.id].photos || []).forEach((p) => photos.push({ ...p, client_id: uuid(), parent_client_id: client_id, target_type: 'inspection', item_id: i.id, caption: i.text.slice(0, 190) })));
      general.forEach((p) => photos.push({ ...p, client_id: uuid(), parent_client_id: client_id, target_type: 'inspection', caption: 'General' }));
      for (const [who, s] of [['Inspector', sig.inspector], ['ICTA representative', sig.icta]]) {
        if (s) photos.push({ client_id: uuid(), parent_client_id: client_id, target_type: 'inspection', kind: 'signature', strokes: s.strokes, signer_name: s.name, signer_role: who, latitude: loc?.latitude, longitude: loc?.longitude });
      }
      await enqueue({ client_id, kind: 'inspection', path: '/inspections/', body, label: `${KIND[kind]} · ${hub.name} · ${fails ? `${fails} fail(s)` : 'all passed'}` }, photos);
      toast('Inspection saved — it will be sent automatically');
      setBusy(false);
      nav.pop();
    };
    if (!sig.icta) {
      Alert.alert('No ICTA signature', 'Submit without the ICTA representative signing?', [{ text: 'Go back', style: 'cancel' }, { text: 'Submit anyway', onPress: go }]);
    } else go();
  };

  if (!hub || !template) {
    return <Screen title="Inspection" onBack={nav.pop}><Muted>{!hub ? 'Hub not found on this phone — sync and try again.' : 'No active checklist for this inspection type.'}</Muted></Screen>;
  }
  return (
    <Screen title={KIND[kind]} subtitle={`${hub.name} · ${hub.code}`} onBack={() => Alert.alert('Leave inspection?', 'Answers on this screen will be lost.', [{ text: 'Stay', style: 'cancel' }, { text: 'Leave', style: 'destructive', onPress: nav.pop }])}
      footer={
        <Row>
          <Text style={{ flex: 1, color: fails ? C.bad : C.text2 }}>{answered}/{items.length} answered · {fails ? `${fails} fail → inspection FAILS` : 'no fails'}</Text>
          <Button kind="primary" title="Submit" onPress={submit} busy={busy} style={{ minWidth: 140 }} />
        </Row>
      }>
      <Card>
        <Row><Badge text={hub.status_label} tone="info" /><Muted>{template.name} v{template.version}</Muted></Row>
        <View style={{ height: 10 }} />
        <Field label="Inspector"><Input value={f.inspector_name} onChangeText={(v) => setF({ ...f, inspector_name: v })} /></Field>
        <Field label="ICTA representative (witness)"><Input value={f.client_representative} onChangeText={(v) => setF({ ...f, client_representative: v })} placeholder="Name" /></Field>
      </Card>
      <Row style={{ marginBottom: 8 }}><H style={{ flex: 1, marginBottom: 0 }}>Checklist</H><Button small title="Mark rest as Pass" onPress={markRestPass} /></Row>
      <Checklist items={items} answers={answers} onChange={setAnswers} />
      <Card style={{ marginTop: 10 }}>
        <H>General remarks & photos</H>
        <Input multiline value={f.remarks} onChangeText={(v) => setF({ ...f, remarks: v })} placeholder="Anything else to record" />
        <View style={{ height: 10 }} />
        <PhotoStrip photos={general} onChange={setGeneral} />
      </Card>
      <Card>
        <H>Signatures</H>
        {[['inspector', 'Inspector', f.inspector_name], ['icta', 'ICTA representative', f.client_representative]].map(([k, l, name]) => (
          <Row key={k} style={{ marginBottom: 8 }}>
            <Text style={{ flex: 1, fontSize: 15 }}>{l}: {sig[k] ? <Text style={{ color: C.good, fontWeight: '700' }}>signed by {sig[k].name}</Text> : <Text style={{ color: C.muted }}>not signed</Text>}</Text>
            <Button small title={sig[k] ? 'Sign again' : 'Sign'} onPress={() => setSigning({ key: k, title: `${l} signature`, name })} />
          </Row>
        ))}
      </Card>
      <SignatureModal visible={!!signing} title={signing?.title} defaultName={signing?.name}
        onCancel={() => setSigning(null)} onDone={(s) => { setSig((x) => ({ ...x, [signing.key]: s })); setSigning(null); }} />
    </Screen>
  );
}
