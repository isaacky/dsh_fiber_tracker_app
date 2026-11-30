import { useEffect, useMemo, useState } from 'react';
import { Alert, Text, View } from 'react-native';
import Checklist, { checklistProblems } from '../components/Checklist';
import PhotoStrip from '../components/PhotoStrip';
import SignatureModal from '../components/SignatureModal';
import { api } from '../api';
import * as D from '../db';
import { useApp } from '../context';
import { currentLocation } from '../media';
import { Badge, Button, C, Card, Field, H, Input, Muted, Row, Screen, toast } from '../ui';
import { localDate, uuid } from '../util';

const KIND = { pre_commissioning: 'Pre-commissioning', commissioning: 'Commissioning' };
const STEPS = [['installed', 'Installed'], ['powered', 'Powered'], ['configured', 'Configured'], ['tested', 'Tested']];
const km = (v) => Number(v || 0).toFixed(3);

/** The hub's build summary and equipment sheet, from the server when online, else the copy saved on the phone. */
function usePrepare(hubId, kind) {
  const [prep, setPrep] = useState(null);
  const [state, setState] = useState('loading'); // loading | live | cached | missing
  useEffect(() => {
    let alive = true;
    const key = `prepare:${hubId}:${kind}`;
    (async () => {
      try {
        const r = await api(`/inspections/prepare/?hub=${hubId}&kind=${kind}`, { timeout: 10000 });
        await D.kvSet(key, { ...r, saved_at: new Date().toISOString() });
        if (alive) { setPrep(r); setState('live'); }
      } catch {
        const c = await D.kvGet(key);
        if (alive) { setPrep(c); setState(c ? 'cached' : 'missing'); }
      }
    })();
    return () => { alive = false; };
  }, [hubId, kind]);
  return { prep, state };
}

function EquipmentCard({ group, checks, setCheck }) {
  return (
    <Card>
      <Row><H style={{ flex: 1, marginBottom: 0 }}>{group.name}</H>
        <Button small title="Tick all" onPress={() => group.equipment.forEach((e) => STEPS.forEach(([k]) => setCheck(e.id, k, true)))} /></Row>
      {group.category ? <Muted>{group.category}</Muted> : null}
      {group.equipment.map((e) => {
        const c = checks[e.id] || {};
        const incomplete = STEPS.some(([k]) => !c[k]);
        return (
          <View key={e.id} style={{ marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: C.line }}>
            <Text style={{ fontSize: 15, fontWeight: '700', color: C.text }}>{e.type_label} {e.model}</Text>
            <Text style={{ fontFamily: 'monospace', color: C.text2, marginBottom: 6 }}>{e.serial}</Text>
            <Row>
              {STEPS.map(([k, l]) => (
                <Button key={k} small kind={c[k] ? 'primary' : undefined} title={`${c[k] ? '✓ ' : ''}${l}`} onPress={() => setCheck(e.id, k, !c[k])} />
              ))}
            </Row>
            <Input style={{ marginTop: 6 }} value={c.remark || ''} onChangeText={(v) => setCheck(e.id, 'remark', v)}
              placeholder={incomplete ? 'Remark (required if any is not ticked)' : 'Remark (optional)'} />
          </View>
        );
      })}
    </Card>
  );
}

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
  const { prep, state: prepState } = usePrepare(hubId, kind);
  const [checks, setChecks] = useState({});
  const setCheck = (id, k, v) => setChecks((c) => ({ ...c, [id]: { ...c[id], [k]: v } }));
  const isPre = kind === 'pre_commissioning';
  const groups = prep?.equipment || [];
  const units = groups.flatMap((g) => g.equipment);
  const eqFails = units.filter((e) => STEPS.some(([k]) => !checks[e.id]?.[k])).length;
  const answered = items.filter((i) => answers[i.id]?.result).length;
  const fails = items.filter((i) => answers[i.id]?.result === 'fail').length + (isPre ? eqFails : 0);

  const markRestPass = () => setAnswers((a) => Object.fromEntries(items.map((i) => [i.id, { ...a[i.id], result: a[i.id]?.result || 'pass' }])));

  const submit = async () => {
    if (isPre && !prep) return Alert.alert('Equipment list not on this phone', 'Connect to the internet once and open this inspection again, so the phone can load the hub\'s institutions and equipment.');
    const problem = checklistProblems(items, answers);
    if (problem) return Alert.alert('Not finished', problem);
    const noRemark = units.find((e) => STEPS.some(([k]) => !checks[e.id]?.[k]) && !(checks[e.id]?.remark || '').trim());
    if (isPre && noRemark) return Alert.alert('Remark needed', `${noRemark.type_label} ${noRemark.serial}: not every box is ticked — add a remark.`);
    if (!sig.inspector) return Alert.alert('Signature needed', 'The inspector must sign.');
    const go = async () => {
      setBusy(true);
      const client_id = uuid();
      const loc = await currentLocation({ timeoutMs: 5000 });
      const body = {
        client_id, hub: hubId, kind, date: localDate(), inspector_name: f.inspector_name.trim(),
        client_representative: f.client_representative.trim(), remarks: f.remarks.trim(),
        results: items.map((i) => ({ item: i.id, result: answers[i.id].result, remark: (answers[i.id].remark || '').trim() })),
        equipment_checks: isPre ? units.map((e) => ({ equipment: e.id, ...Object.fromEntries(STEPS.map(([k]) => [k, !!checks[e.id]?.[k]])), remark: (checks[e.id]?.remark || '').trim() })) : [],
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
          <Text style={{ flex: 1, color: fails ? C.bad : C.text2 }}>{answered}/{items.length} answered · {fails ? `${fails} problem(s) → inspection FAILS` : 'no fails'}</Text>
          <Button kind="primary" title="Submit" onPress={submit} busy={busy} style={{ minWidth: 140 }} />
        </Row>
      }>
      <Card>
        <Row><Badge text={hub.status_label} tone="info" /><Muted>{template.name} v{template.version}</Muted></Row>
        <View style={{ height: 10 }} />
        <Field label="Inspector"><Input value={f.inspector_name} onChangeText={(v) => setF({ ...f, inspector_name: v })} /></Field>
        <Field label="ICTA representative (witness)"><Input value={f.client_representative} onChangeText={(v) => setF({ ...f, client_representative: v })} placeholder="Name" /></Field>
      </Card>
      <Card>
        <H>Fibre built</H>
        {prepState === 'loading' ? <Muted>Loading…</Muted> : !prep ? <Muted>Not on this phone yet — connect once to load it.</Muted> : (
          <>
            {prep.build_summary.cores.map((r) => (
              <Row key={r.core}><Text style={{ flex: 1, color: C.text }}>{r.label}</Text><Text style={{ color: C.text2 }}>{km(r.built_km)} of {km(r.design_km)} km{r.pct != null ? ` · ${r.pct}%` : ''}</Text></Row>
            ))}
            <Row style={{ marginTop: 4 }}><Text style={{ flex: 1, fontWeight: '700', color: C.text }}>All cores</Text><Text style={{ fontWeight: '700', color: C.text }}>{km(prep.build_summary.total.built_km)} of {km(prep.build_summary.total.design_km)} km</Text></Row>
            {prepState === 'cached' && <Muted style={{ marginTop: 6 }}>Offline — figures saved {String(prep.saved_at || '').slice(0, 16).replace('T', ' ')}.</Muted>}
          </>
        )}
      </Card>
      {isPre && prep && (
        <>
          <Row style={{ marginBottom: 8 }}><H style={{ flex: 1, marginBottom: 0 }}>Institutions & equipment</H>
            {units.length > 0 && <Button small title="Tick everything" onPress={() => units.forEach((e) => STEPS.forEach(([k]) => setCheck(e.id, k, true)))} />}</Row>
          {!units.length && <Card><Text style={{ color: C.bad }}>No equipment is registered as installed on this hub. Record the installations first.</Text></Card>}
          {groups.filter((g) => g.equipment.length).map((g) => <EquipmentCard key={g.institution ?? 'site'} group={g} checks={checks} setCheck={setCheck} />)}
          {groups.some((g) => g.institution && !g.equipment.length) && (
            <Card><Muted>No equipment registered at: {groups.filter((g) => g.institution && !g.equipment.length).map((g) => g.name).join(', ')}</Muted></Card>
          )}
        </>
      )}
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
