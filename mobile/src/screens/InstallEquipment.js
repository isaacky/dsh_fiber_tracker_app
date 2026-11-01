// Record an installation: scan the serial, confirm what it is and where it went. Works offline.
import { useEffect, useMemo, useState } from 'react';
import { Alert, Text, View } from 'react-native';
import PhotoStrip from '../components/PhotoStrip';
import ScanModal from '../components/ScanModal';
import { api } from '../api';
import { useApp } from '../context';
import * as D from '../db';
import { currentLocation } from '../media';
import { cleanSerial, serialKey } from '../serial';
import { Badge, Button, C, Card, Field, H, Input, Muted, Row, Screen, SearchPicker, Segmented, toast } from '../ui';
import { coord, localDate, uuid } from '../util';

const INSTALLED = ['installed', 'configured', 'online'];

export default function InstallEquipment() {
  const { data, nav, enqueue, reloadData } = useApp();
  const hubs = useMemo(() => data.hubs.map((h) => ({ value: h.id, label: h.name, sub: `${h.code} · ${h.county}` })), [data.hubs]);
  const types = data.choices.equipment_types || [];
  const [hub, setHub] = useState(data.hubs.length === 1 ? data.hubs[0].id : null);
  const [day, setDay] = useState(0);
  const blank = { serial: '', type: null, model: '', institution: null, notes: '' };
  const [f, setF] = useState(blank);
  const [photos, setPhotos] = useState([]);
  const [scanning, setScanning] = useState(false);
  const [remote, setRemote] = useState(null); // server lookup for units not on the phone
  const [gps, setGps] = useState(null);
  const [busy, setBusy] = useState(false);
  const [count, setCount] = useState(0);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));

  useEffect(() => { currentLocation().then(setGps); }, []);

  const key = serialKey(f.serial);
  const local = useMemo(() => (key ? (data.equipment || []).find((e) => (e.serial_key || serialKey(e.serial)) === key) : null), [key, data.equipment]);

  // Not on the phone? Ask the server (if online) — it may be stock booked to another hub, or already installed.
  useEffect(() => {
    setRemote(null);
    if (!key || local) return undefined;
    let alive = true;
    api(`/equipment/lookup/?serial=${encodeURIComponent(f.serial)}`, { timeout: 8000 })
      .then((r) => alive && setRemote(r)).catch(() => alive && setRemote({ offline: true }));
    return () => { alive = false; };
  }, [key, local, f.serial]);

  const known = local ? { ...local, hub_name: data.hubs.find((h) => h.id === local.hub)?.name, institution_name: local.institution }
    : remote?.found && remote.visible ? remote : null;
  const isNew = !!key && !known && !(remote?.found && !remote.visible);
  const type = known ? known.type : f.type;
  const insts = useMemo(() => (data.institutions || []).filter((i) => i.hub === hub)
    .map((i) => ({ value: i.id, label: i.name, sub: `${i.category.replace('_', ' ')}${i.connected ? ' · connected' : ''}` })), [data.institutions, hub]);
  const models = (data.equipment_models || {})[type] || [];

  let state = null; // what the crew needs to know about this serial
  if (key && known) {
    if (INSTALLED.includes(known.status)) {
      state = known.hub === hub
        ? { tone: 'warn', text: `Already recorded as installed${known.institution_name ? ` at ${known.institution_name}` : ` at hub ${known.hub_name || ''}`}.`, blockIfSamePlace: true }
        : { tone: 'bad', text: `Already installed at ${known.institution_name || known.hub_name}. If it was moved, record a swap on a fault ticket.`, block: true };
    } else if (['faulty', 'rma'].includes(known.status)) {
      state = { tone: 'bad', text: `This unit is marked ${known.status === 'rma' ? 'returned to vendor' : 'faulty'} — do not install it.`, block: true };
    } else {
      state = { tone: 'good', text: `In store${known.hub_name ? ` for ${known.hub_name}` : ''} · ${known.type_label || known.type?.toUpperCase()} ${known.model || ''}. It will be marked installed.` };
    }
  } else if (key && remote?.found && !remote.visible) {
    state = { tone: 'bad', text: 'This serial belongs to a hub you are not assigned to. Ask the PM.', block: true };
  } else if (key && isNew) {
    state = { tone: 'info', text: remote?.offline ? 'Not on this phone (offline — the server will check when it syncs). Enter what it is below.' : 'New unit — not registered yet. Enter what it is below.' };
  }

  const reset = () => { setF((x) => ({ ...blank, type: x.type, model: x.model })); setPhotos([]); setRemote(null); };

  const save = async () => {
    if (!hub) return Alert.alert('Choose the hub');
    if (!key) return Alert.alert('Scan the serial number first');
    if (state?.block) return Alert.alert('Cannot install', state.text);
    if (isNew && !type) return Alert.alert('What is it?', 'Choose the type of unit (ONU, OLT …).');
    if (isNew && !f.model.trim()) return Alert.alert('Model', 'Enter the model printed on the label.');
    if (type === 'onu' && !f.institution) return Alert.alert('Which institution?', 'An ONU is installed at an institution — choose it.');
    setBusy(true);
    const client_id = uuid();
    const body = {
      client_id, serial: cleanSerial(f.serial), hub, type, model: f.model.trim(), institution: f.institution,
      installed_on: localDate(-day), latitude: coord(gps?.latitude), longitude: coord(gps?.longitude), notes: f.notes.trim(),
    };
    const typeLabel = types.find((t) => t.value === type)?.label || type?.toUpperCase();
    const where = f.institution ? insts.find((i) => i.value === f.institution)?.label : data.hubs.find((h) => h.id === hub)?.name;
    await enqueue(
      { client_id, kind: 'equipment_install', path: '/equipment/install/', body, label: `${typeLabel} ${body.serial} → ${where}` },
      photos.map((p) => ({ ...p, client_id: uuid(), parent_client_id: client_id, target_type: 'equipment', caption: `${typeLabel} ${body.serial}` })),
    );
    // remember it on the phone so the next scan knows it is installed
    await D.patchBootstrap((d) => {
      const row = { id: known?.id || `local-${client_id}`, hub, type, type_label: typeLabel, serial: body.serial, serial_key: key,
        model: body.model || known?.model || '', status: 'installed', institution: f.institution ? where : null, institution_id: f.institution };
      const list = (d.equipment || []).filter((e) => (e.serial_key || serialKey(e.serial)) !== key);
      return { ...d, equipment: [...list, row] };
    });
    await reloadData();
    setBusy(false);
    setCount((n) => n + 1);
    toast(`${typeLabel} ${body.serial} saved — scan the next unit`);
    reset();
  };

  return (
    <Screen title="Install equipment" subtitle={count ? `${count} recorded this session` : 'Scan the serial on the label'} onBack={nav.pop}
      footer={<Button kind="primary" title="Save installation" onPress={save} busy={busy} disabled={!key || !hub || !!state?.block} />}>
      <Field label="Hub"><SearchPicker title="Choose hub" value={hub} options={hubs} onChange={(v) => { setHub(v); set('institution', null); }} placeholder="Tap to search hubs…" /></Field>

      <Card>
        <H>Serial number</H>
        {key ? (
          <View>
            <Text style={{ fontSize: 22, fontWeight: '700', fontFamily: 'monospace', color: C.text }}>{cleanSerial(f.serial)}</Text>
            {state && <View style={{ marginTop: 6 }}><Badge tone={state.tone} text={state.tone === 'good' ? 'Found' : state.tone === 'info' ? 'New' : state.tone === 'warn' ? 'Already recorded' : 'Stop'} /><Text style={{ marginTop: 6, color: state.tone === 'bad' ? C.bad : C.text2 }}>{state.text}</Text></View>}
            <Row style={{ marginTop: 10 }}><Button small title="Scan again" onPress={() => setScanning(true)} /><Button small title="Clear" onPress={reset} /></Row>
          </View>
        ) : (
          <Button kind="primary" title="📷  Scan barcode / QR" onPress={() => setScanning(true)} />
        )}
      </Card>

      {key && !state?.block && <>
        {isNew && (
          <>
            <Field label="Type of unit">
              <Segmented wrap value={f.type} onChange={(v) => set('type', v)} options={types.map((t) => ({ value: t.value, label: t.label }))} />
            </Field>
            <Field label="Model" hint={models.length ? 'Tap a model used before, or type it' : undefined}>
              <Input value={f.model} onChangeText={(v) => set('model', v)} placeholder="As printed on the label" autoCapitalize="characters" />
              {models.length > 0 && <Row style={{ marginTop: 6 }}>{models.slice(0, 6).map((m) => <Button key={m} small title={m} onPress={() => set('model', m)} />)}</Row>}
            </Field>
          </>
        )}
        <Field label={type === 'onu' ? 'Institution (required for an ONU)' : 'Institution (leave empty if at the hub site)'}>
          <SearchPicker title="Choose institution" value={f.institution} options={insts} onChange={(v) => set('institution', v)}
            placeholder={hub ? (insts.length ? 'Tap to search institutions…' : 'No institutions on this hub') : 'Choose the hub first'} disabled={!hub || !insts.length} />
        </Field>
        <Field label="Installed">
          <Segmented value={day} onChange={setDay} options={[{ value: 0, label: 'Today' }, { value: 1, label: 'Yesterday' }, { value: 2, label: '2 days ago' }]} />
        </Field>
        <Field label="Photo of the label / installation (recommended)">
          <PhotoStrip photos={photos} onChange={setPhotos} max={3} />
        </Field>
        <Field label="Notes"><Input value={f.notes} onChangeText={(v) => set('notes', v)} placeholder="Optional — e.g. mounted in server room" /></Field>
        <Muted>{gps ? `GPS ±${gps.accuracy || '?'} m will be saved with the installation.` : 'No GPS fix — the installation is saved without a location.'}</Muted>
      </>}

      <ScanModal visible={scanning} onClose={() => setScanning(false)} onScan={(v) => { setScanning(false); setF((x) => ({ ...x, serial: v })); }} />
    </Screen>
  );
}
