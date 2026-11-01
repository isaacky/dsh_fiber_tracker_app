import { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Linking, Modal, Text, View } from 'react-native';
import PhotoStrip from '../components/PhotoStrip';
import ScanModal from '../components/ScanModal';
import { cleanSerial, serialKey } from '../serial';
import { useApp } from '../context';
import * as D from '../db';
import { currentLocation } from '../media';
import { refreshCounts } from '../sync';
import { Badge, Button, C, Card, Field, H, Input, KV, Muted, Row, Screen, SearchPicker, toast } from '../ui';
import { coord, dueText, nowIso, uuid, when } from '../util';
import { PRIO_TONE, STATUS_TONE } from './Jobs';

const LABEL = { en_route: 'Technician en route', on_site: 'On site', resolved: 'Service restored' };

function Sheet({ visible, title, onClose, children }) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, backgroundColor: 'rgba(0,0,0,.4)', justifyContent: 'flex-end' }}>
        <View style={{ backgroundColor: C.bg, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 16, paddingBottom: 28, maxWidth: 900, width: '100%', alignSelf: 'center' }}>
          <H>{title}</H>
          {children}
        </View>
      </View>
    </Modal>
  );
}

export default function TicketScreen({ id }) {
  const { data, user, nav, enqueue, reloadData, doSync } = useApp();
  const t = (data.tickets || []).find((x) => x.id === id);
  const [sheet, setSheet] = useState(null);
  const [form, setForm] = useState({});
  const [photos, setPhotos] = useState([]);
  const [pending, setPending] = useState([]);
  const isAdmin = ['pm', 'noc'].includes(user.effective_role);
  const canAct = t && (t.assigned_to === user.id || isAdmin);

  const loadPending = useCallback(async () => {
    const all = await D.listOutbox(user.id, null, 200);
    setPending(all.filter((o) => o.path.startsWith(`/maintenance/tickets/${id}/`) && o.status !== 'sent'));
  }, [user.id, id]);
  useEffect(() => { loadPending(); }, [loadPending, data]);

  const units = useMemo(() => (data.equipment || []).filter((e) => t && e.hub === t.hub && typeof e.id === 'number' && !['faulty', 'rma'].includes(e.status)), [data.equipment, t]);
  const [scan, setScan] = useState(null); // 'removed' | 'new'
  const onScanned = (value) => {
    const which = scan;
    setScan(null);
    if (which === 'removed') {
      const hit = units.find((e) => (e.serial_key || serialKey(e.serial)) === serialKey(value));
      if (hit) { setForm((x) => ({ ...x, removed: hit.id })); toast(`${hit.type_label} ${hit.serial} selected`); }
      else Alert.alert('Not on this hub', `${value} is not registered on ${t.hub_name}. Choose the unit from the list, or ask the NOC to register it.`);
    } else {
      const old = units.find((e) => e.id === form.removed);
      if (old && (old.serial_key || serialKey(old.serial)) === serialKey(value)) {
        Alert.alert('Same unit', 'That is the faulty unit you are removing — scan the new one.');
        return;
      }
      setForm((x) => ({ ...x, new_serial: cleanSerial(value) }));
    }
  };
  const equipment = useMemo(() => units
    .map((e) => ({ value: e.id, label: `${e.type_label} ${e.serial}`, sub: `${e.model}${e.institution ? ` · ${e.institution}` : ' · hub site'}` })), [units]);
  const mats = useMemo(() => data.materials.map((m) => ({ value: m.id, label: m.name, sub: `${m.code} · ${m.unit}` })), [data.materials]);

  if (!t) return <Screen title="Ticket" onBack={nav.pop}><Muted>This ticket is no longer in your list (it may have been closed or re-assigned).</Muted></Screen>;

  const patchLocal = async (patch) => {
    await D.patchBootstrap((d) => ({ ...d, tickets: d.tickets.map((x) => (x.id === id ? { ...x, ...patch } : x)) }));
    await reloadData();
  };
  const send = async (kind, path, body, label) => {
    const client_id = uuid();
    await enqueue({ client_id, kind, path, body: { ...body, client_id }, label: `${t.number} · ${label}` });
    loadPending();
  };

  const move = async (to, extra = {}) => {
    const loc = await currentLocation({ timeoutMs: 8000 });
    const at = nowIso();
    await send('ticket_move', `/maintenance/tickets/${id}/move/`, { to, at, latitude: coord(loc?.latitude), longitude: coord(loc?.longitude), ...extra }, LABEL[to]);
    const stamp = { en_route: { en_route_at: at }, on_site: { arrived_at: at }, resolved: { resolved_at: at, arrived_at: t.arrived_at || at, resolution: extra.resolution, root_cause: extra.root_cause } }[to];
    await patchLocal({ status: to, status_label: LABEL[to], ...stamp });
    toast(`${LABEL[to]} — saved${loc ? ' with GPS' : ''}`);
  };

  const savePhotos = async () => {
    for (const p of photos) await D.addPhoto(user.id, { ...p, client_id: uuid(), target_type: 'ticket', target_id: id, caption: t.number });
    setPhotos([]);
    await refreshCounts(user.id);
    doSync();
    toast('Photos saved — they will be sent automatically');
  };

  const navigate = () => {
    if (!t.hub_lat) return Alert.alert('No location', 'This hub has no GPS coordinates yet.');
    Linking.openURL(`geo:${t.hub_lat},${t.hub_lng}?q=${t.hub_lat},${t.hub_lng}(${encodeURIComponent(t.hub_name)})`);
  };

  const resp = dueText(t.response_due, t.arrived_at || t.resolved_at);
  const rest = dueText(t.restore_due, t.resolved_at);
  const open = ['assigned', 'en_route', 'on_site'].includes(t.status);

  return (
    <Screen title={t.number} subtitle={t.hub_name} onBack={nav.pop}>
      <Card>
        <Row><Badge text={t.priority.toUpperCase()} tone={PRIO_TONE[t.priority]} /><Badge text={t.status_label} tone={STATUS_TONE[t.status]} /><Muted>{t.category_label}</Muted></Row>
        <Text style={{ fontSize: 18, fontWeight: '700', marginVertical: 8 }}>{t.title}</Text>
        {!!t.description && <Text style={{ color: C.text2, marginBottom: 8 }}>{t.description}</Text>}
        <KV k="Hub" v={`${t.hub_name} (${t.hub_code}) · ${t.county}`} />
        {!!t.institution_name && <KV k="Institution" v={t.institution_name} />}
        {!!t.equipment_label && <KV k="Equipment" v={t.equipment_label} />}
        <KV k="Reported" v={`${when(t.reported_at)}${t.reported_by_name ? ` · ${t.reported_by_name}` : ''}`} />
        <KV k="Be on site by" v={<Text>{when(t.response_due)}  <Text style={{ color: { bad: C.bad, warn: C.warn, good: C.good }[resp.tone] || C.info, fontWeight: '700' }}>{resp.text}</Text></Text>} />
        <KV k="Restore by" v={<Text>{when(t.restore_due)}  <Text style={{ color: { bad: C.bad, warn: C.warn, good: C.good }[rest.tone] || C.info, fontWeight: '700' }}>{rest.text}</Text></Text>} />
        <Button style={{ marginTop: 10 }} title="🧭  Directions to hub" onPress={navigate} />
      </Card>

      {canAct && open && (
        <Card>
          <H>Update</H>
          {t.status === 'assigned' && <Button title="Start travelling (en route)" onPress={() => move('en_route')} style={{ marginBottom: 8 }} />}
          {['assigned', 'en_route'].includes(t.status) && <Button kind="primary" title="I have arrived on site" onPress={() => move('on_site')} style={{ marginBottom: 8 }} />}
          <Button kind={t.status === 'on_site' ? 'primary' : 'default'} title="Service restored" onPress={() => { setForm({}); setSheet('resolve'); }} style={{ marginBottom: 8 }} />
          <Row>
            <Button small title="Add note" onPress={() => { setForm({}); setSheet('note'); }} />
            <Button small title="Material used" onPress={() => { setForm({}); setSheet('material'); }} />
            <Button small title="Swap equipment" onPress={() => { setForm({}); setSheet('swap'); }} />
          </Row>
          <Muted style={{ marginTop: 8 }}>Times and GPS are recorded when you tap, even offline.</Muted>
        </Card>
      )}
      {!canAct && <Muted style={{ marginBottom: 10 }}>This ticket is assigned to {t.assigned_to_name || 'nobody yet'} — view only.</Muted>}
      {t.status === 'resolved' && <Card><H>Restored</H><Text>{t.resolution}</Text><Muted>The NOC will confirm and close the ticket.</Muted></Card>}

      {canAct && (
        <Card>
          <H>Photos</H>
          <PhotoStrip photos={photos} onChange={setPhotos} />
          {photos.length > 0 && <Button kind="primary" style={{ marginTop: 8 }} title={`Save ${photos.length} photo${photos.length === 1 ? '' : 's'} to ticket`} onPress={savePhotos} />}
        </Card>
      )}

      {pending.length > 0 && (
        <Card>
          <H>Waiting to send ({pending.length})</H>
          {pending.map((o) => <Text key={o.id} style={{ color: o.status === 'failed' ? C.bad : C.text2, marginBottom: 4 }}>• {o.label.replace(`${t.number} · `, '')}{o.status === 'failed' ? ` — ${o.error}` : ''}</Text>)}
        </Card>
      )}

      <Sheet visible={sheet === 'resolve'} title="Service restored" onClose={() => setSheet(null)}>
        <Field label="Root cause"><SearchPicker title="Root cause" value={form.root_cause} options={data.choices.root_causes} onChange={(v) => setForm({ ...form, root_cause: v })} /></Field>
        <Field label="What did you do?"><Input multiline value={form.resolution || ''} onChangeText={(v) => setForm({ ...form, resolution: v })} placeholder="e.g. Spliced 2 joints, tested end to end, institution confirmed" /></Field>
        <Row style={{ justifyContent: 'flex-end' }}>
          <Button title="Cancel" onPress={() => setSheet(null)} />
          <Button kind="primary" title="Confirm restored" disabled={!form.root_cause || !(form.resolution || '').trim()} onPress={() => { setSheet(null); move('resolved', { root_cause: form.root_cause, resolution: form.resolution.trim() }); }} />
        </Row>
      </Sheet>
      <Sheet visible={sheet === 'note'} title="Add note" onClose={() => setSheet(null)}>
        <Input multiline autoFocus value={form.note || ''} onChangeText={(v) => setForm({ note: v })} placeholder="Progress, findings, what is needed…" />
        <Row style={{ justifyContent: 'flex-end', marginTop: 12 }}>
          <Button title="Cancel" onPress={() => setSheet(null)} />
          <Button kind="primary" title="Save note" disabled={!(form.note || '').trim()} onPress={async () => {
            setSheet(null);
            const loc = await currentLocation({ timeoutMs: 5000 });
            await send('ticket_note', `/maintenance/tickets/${id}/note/`, { note: form.note.trim(), at: nowIso(), latitude: coord(loc?.latitude), longitude: coord(loc?.longitude) }, 'Note');
            toast('Note saved');
          }} />
        </Row>
      </Sheet>
      <Sheet visible={sheet === 'material'} title="Material used" onClose={() => setSheet(null)}>
        <Field label="Material"><SearchPicker title="Material" value={form.material} options={mats} onChange={(v) => setForm({ ...form, material: v })} /></Field>
        <Field label="Quantity"><Input keyboardType="decimal-pad" value={form.quantity || ''} onChangeText={(v) => setForm({ ...form, quantity: v })} /></Field>
        <Row style={{ justifyContent: 'flex-end' }}>
          <Button title="Cancel" onPress={() => setSheet(null)} />
          <Button kind="primary" title="Save" disabled={!form.material || !(Number(form.quantity) > 0)} onPress={async () => {
            setSheet(null);
            const m = data.materials.find((x) => x.id === form.material);
            await send('ticket_material', `/maintenance/tickets/${id}/materials/`, { material: form.material, quantity: String(form.quantity) }, `${m.name} ${form.quantity} ${m.unit}`);
            toast('Material saved');
          }} />
        </Row>
      </Sheet>
      <Sheet visible={sheet === 'swap'} title="Swap equipment" onClose={() => setSheet(null)}>
        <Field label="Faulty unit removed">
          <Row style={{ flexWrap: 'nowrap' }}>
            <View style={{ flex: 1 }}><SearchPicker title="Unit removed" value={form.removed} options={equipment} onChange={(v) => setForm({ ...form, removed: v })} placeholder="Search serial…" /></View>
            <Button small title="📷 Scan" onPress={() => setScan('removed')} />
          </Row>
        </Field>
        <Field label="Serial of the new unit">
          <Row style={{ flexWrap: 'nowrap' }}>
            <View style={{ flex: 1 }}><Input autoCapitalize="characters" value={form.new_serial || ''} onChangeText={(v) => setForm({ ...form, new_serial: v })} /></View>
            <Button small title="📷 Scan" onPress={() => setScan('new')} />
          </Row>
        </Field>
        <Field label="Model (only if it is a new unit)"><Input value={form.new_model || ''} onChangeText={(v) => setForm({ ...form, new_model: v })} /></Field>
        <Row style={{ justifyContent: 'flex-end' }}>
          <Button title="Cancel" onPress={() => setSheet(null)} />
          <Button kind="primary" title="Record swap" disabled={!form.removed || !(form.new_serial || '').trim()} onPress={async () => {
            setSheet(null);
            const old = data.equipment.find((e) => e.id === form.removed);
            await send('ticket_swap', `/maintenance/tickets/${id}/swap/`, { removed: form.removed, new_serial: cleanSerial(form.new_serial), new_model: (form.new_model || '').trim() }, `Swap ${old?.serial} → ${cleanSerial(form.new_serial)}`);
            await D.patchBootstrap((d) => ({ ...d, equipment: d.equipment.map((e) => (e.id === form.removed ? { ...e, status: 'faulty' } : e))
              .map((e) => ((e.serial_key || serialKey(e.serial)) === serialKey(form.new_serial) ? { ...e, status: 'installed', institution: old?.institution } : e)) }));
            await reloadData();
            toast('Swap saved — the removed unit will be marked faulty');
          }} />
        </Row>
      </Sheet>
      <ScanModal visible={!!scan} title={scan === 'removed' ? 'Scan the faulty unit' : 'Scan the new unit'} onClose={() => setScan(null)} onScan={onScanned}
        known={scan === 'removed' ? units.map((e) => ({ key: e.serial_key || serialKey(e.serial), label: e.serial })) : []} />
    </Screen>
  );
}
