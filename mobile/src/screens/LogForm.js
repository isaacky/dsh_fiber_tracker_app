import { useEffect, useMemo, useState } from 'react';
import { Alert, Text, View } from 'react-native';
import PhotoStrip from '../components/PhotoStrip';
import { useApp } from '../context';
import { currentLocation } from '../media';
import { Button, C, Card, Field, H, Input, Muted, Row, Screen, SearchPicker, Segmented, toast } from '../ui';
import { coord, localDate, uuid } from '../util';

const BUILD = ['cable_installation', 'aerial_stringing'];

function suggest(materials, activity, core, km) {
  const k = Number(km) || 0;
  const out = [];
  const add = (m, q) => m && q > 0 && out.push({ material: m.id, quantity: String(Math.round(q)) });
  const find = (fn) => materials.find(fn);
  if (BUILD.includes(activity)) add(find((m) => m.category === 'cable' && Number(m.core) === Number(core)), k * 1040);
  if (activity === 'aerial_stringing') add(find((m) => /pole/i.test(m.name)), k * 20);
  if (activity === 'trenching' || activity === 'duct_laying') {
    add(find((m) => m.category === 'duct' && /duct/i.test(m.name)), k * 1020);
    add(find((m) => m.category === 'duct' && /tape/i.test(m.name)), k * 1000);
  }
  if (activity === 'splicing') add(find((m) => m.category === 'closure'), 1);
  return out;
}

export default function LogForm() {
  const { data, user, nav, enqueue } = useApp();
  const hubs = useMemo(() => data.hubs.map((h) => ({ value: h.id, label: h.name, sub: `${h.code} · ${h.county} · ${h.status_label}` })), [data.hubs]);
  const mats = useMemo(() => data.materials.map((m) => ({ value: m.id, label: m.name, sub: `${m.code} · ${m.unit}` })), [data.materials]);
  const activities = data.choices.activities;
  const [f, setF] = useState({ day: 0, hub: null, activity: 'aerial_stringing', core: 48, km: '', skilled: '', unskilled: '', staff: '', notes: '', materials: [] });
  const [touched, setTouched] = useState(false);
  const [photos, setPhotos] = useState([]);
  const [gps, setGps] = useState({ state: 'finding' });
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));

  useEffect(() => {
    let alive = true;
    currentLocation().then((loc) => alive && setGps(loc ? { state: 'ok', ...loc } : { state: 'none' }));
    return () => { alive = false; };
  }, []);
  useEffect(() => {
    if (!touched) setF((x) => ({ ...x, materials: suggest(data.materials, x.activity, x.core, x.km) }));
  }, [f.activity, f.core, f.km, touched, data.materials]);

  const setMat = (i, k, v) => { setTouched(true); setF((x) => ({ ...x, materials: x.materials.map((m, j) => (j === i ? { ...m, [k]: v } : m)) })); };
  const unit = (id) => data.materials.find((m) => m.id === id)?.unit || '';
  const hub = data.hubs.find((h) => h.id === f.hub);
  const needsCore = BUILD.includes(f.activity) || f.activity === 'splicing';

  const save = async () => {
    const km = Number(String(f.km).replace(',', '.')) || 0;
    if (!f.hub) return Alert.alert('Choose the hub');
    if (BUILD.includes(f.activity) && km <= 0) return Alert.alert('Enter the kilometres', 'How many km of cable were installed today?');
    if (km > 50) return Alert.alert('Check the distance', 'More than 50 km in one day is not accepted.');
    setBusy(true);
    const client_id = uuid();
    const body = {
      client_id, date: localDate(-f.day), hub: f.hub, activity: f.activity, core: needsCore ? f.core : null,
      km: km.toFixed(3), casuals_skilled: Number(f.skilled) || 0, casuals_unskilled: Number(f.unskilled) || 0, staff: Number(f.staff) || 0, notes: f.notes.trim(),
      latitude: gps.state === 'ok' ? coord(gps.latitude) : null, longitude: gps.state === 'ok' ? coord(gps.longitude) : null,
      materials: f.materials.filter((m) => m.material && Number(m.quantity) > 0).map((m) => ({ material: m.material, quantity: String(m.quantity) })),
    };
    const actLabel = activities.find((a) => a.value === f.activity)?.label || f.activity;
    await enqueue(
      { client_id, kind: 'log', path: '/logs/', body, label: `${hub.name} · ${actLabel} · ${km} km · ${body.date}` },
      photos.map((p) => ({ ...p, client_id: uuid(), parent_client_id: client_id, target_type: 'daily_log', caption: `${hub.name} ${body.date}` })),
    );
    toast('Saved on the phone — it will be sent automatically');
    setBusy(false);
    nav.pop();
  };

  return (
    <Screen title="Record daily build" subtitle={user.subcontractor_name || user.full_name} onBack={nav.pop}
      footer={<Button kind="primary" title="Save log" onPress={save} busy={busy} />}>
      <Field label="Date">
        <Segmented value={f.day} onChange={(v) => set('day', v)} options={[{ value: 0, label: 'Today' }, { value: 1, label: 'Yesterday' }, { value: 2, label: '2 days ago' }]} />
      </Field>
      <Field label="Hub">
        <SearchPicker title="Choose hub" value={f.hub} options={hubs} onChange={(v) => set('hub', v)} placeholder="Tap to search hubs…" />
      </Field>
      <Field label="Activity">
        <Segmented wrap value={f.activity} onChange={(v) => set('activity', v)} options={activities.map((a) => ({ value: a.value, label: a.label.replace(' (underground)', '') }))} />
      </Field>
      {needsCore && (
        <Field label="Core count">
          <Segmented value={f.core} onChange={(v) => set('core', v)} options={data.choices.cores.map((c) => ({ value: c.value, label: c.value === 2 ? '2 drop' : String(c.value) }))} />
        </Field>
      )}
      <Row style={{ alignItems: 'flex-start' }}>
        <View style={{ flex: 1, minWidth: 140 }}><Field label="Distance (km)"><Input keyboardType="decimal-pad" value={f.km} onChangeText={(v) => set('km', v)} placeholder="0.00" /></Field></View>
        <View style={{ flex: 1, minWidth: 110 }}><Field label="Staff"><Input keyboardType="number-pad" value={f.staff} onChangeText={(v) => set('staff', v)} placeholder="0" /></Field></View>
      </Row>
      <Row style={{ alignItems: 'flex-start' }}>
        <View style={{ flex: 1, minWidth: 130 }}><Field label="Skilled casuals"><Input keyboardType="number-pad" value={f.skilled} onChangeText={(v) => set('skilled', v)} placeholder="0" /></Field></View>
        <View style={{ flex: 1, minWidth: 130 }}><Field label="Unskilled casuals"><Input keyboardType="number-pad" value={f.unskilled} onChangeText={(v) => set('unskilled', v)} placeholder="0" /></Field></View>
      </Row>

      <Card>
        <H>Materials used</H>
        {!touched && f.materials.length > 0 && <Muted style={{ marginBottom: 8 }}>Suggested from the distance — change to what was actually used.</Muted>}
        {f.materials.map((m, i) => (
          <View key={i} style={{ marginBottom: 10 }}>
            <SearchPicker title="Choose material" value={m.material} options={mats} onChange={(v) => setMat(i, 'material', v)} placeholder="Material…" />
            <Row style={{ marginTop: 6 }}>
              <Input style={{ flex: 1 }} keyboardType="decimal-pad" value={m.quantity} onChangeText={(v) => setMat(i, 'quantity', v)} placeholder="Quantity" />
              <Text style={{ width: 40, color: C.muted }}>{unit(m.material)}</Text>
              <Button small kind="danger" title="Remove" onPress={() => { setTouched(true); setF((x) => ({ ...x, materials: x.materials.filter((_, j) => j !== i) })); }} />
            </Row>
          </View>
        ))}
        <Button small title="+ Add material" onPress={() => { setTouched(true); setF((x) => ({ ...x, materials: [...x.materials, { material: null, quantity: '' }] })); }} />
      </Card>

      <Field label="Notes / issues">
        <Input multiline value={f.notes} onChangeText={(v) => set('notes', v)} placeholder="Blockages, wayleave issues, weather…" />
      </Field>

      <Card>
        <H>Photos</H>
        <PhotoStrip photos={photos} onChange={setPhotos} />
      </Card>
      <Muted>
        {gps.state === 'finding' ? 'Getting GPS location…' : gps.state === 'ok' ? `GPS location attached (±${gps.accuracy} m)` : 'No GPS location — allow location access to attach one.'}
      </Muted>
    </Screen>
  );
}
