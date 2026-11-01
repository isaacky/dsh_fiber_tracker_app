import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Image, Modal, ScrollView, Text, View } from 'react-native';
import { api, mediaUrl } from '../api';
import { useApp } from '../context';
import { Badge, Button, C, Card, H, Input, KV, Muted, Row, Screen, toast } from '../ui';
import { when } from '../util';

export default function LogView({ id, onDone }) {
  const { nav } = useApp();
  const [d, setD] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [err, setErr] = useState('');
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setD(await api(`/logs/${id}/`));
      setPhotos(await api(`/attachments/?target_type=daily_log&target_id=${id}`));
    } catch (e) { setErr(e.message); }
  }, [id]);
  useEffect(() => { load(); }, [load]);

  const review = async (action, note = '') => {
    setBusy(true);
    try {
      await api(`/logs/${id}/${action}/`, { method: 'POST', body: { note } });
      toast(action === 'approve' ? 'Log approved' : 'Log rejected');
      onDone?.();
      nav.pop();
    } catch (e) { Alert.alert('Not done', e.message); }
    setBusy(false);
  };

  return (
    <Screen title="Build log" subtitle={d ? `${d.hub_name} · ${d.date}` : ''} onBack={nav.pop}
      footer={d?.can_review && (
        <Row style={{ justifyContent: 'flex-end' }}>
          <Button kind="danger" title="Reject" onPress={() => setRejecting(true)} disabled={busy} />
          <Button kind="primary" title="Approve" onPress={() => review('approve')} busy={busy} style={{ minWidth: 140 }} />
        </Row>
      )}>
      {!!err && <Text style={{ color: C.bad }}>{err}</Text>}
      {!d && !err && <ActivityIndicator color={C.accent} />}
      {d && (
        <>
          <Card>
            <Row style={{ marginBottom: 6 }}><Badge text={d.status_label} tone={{ approved: 'good', rejected: 'bad', submitted: 'info' }[d.status]} /></Row>
            <KV k="Hub" v={`${d.hub_name} (${d.hub_code})`} />
            <KV k="Activity" v={d.activity_label} />
            <KV k="Core" v={d.core ? `${d.core}-core` : '—'} />
            <KV k="Distance" v={`${d.km} km`} />
            <KV k="Casuals (skilled / unskilled)" v={`${d.casuals_skilled ?? 0} / ${d.casuals_unskilled ?? d.casuals}`} />
            <KV k="Staff" v={String(d.staff)} />
            <KV k="Recorded by" v={`${d.created_by_name || '—'} · ${when(d.created_at)}`} />
            <KV k="GPS" v={d.latitude ? `${d.latitude}, ${d.longitude}` : 'none'} />
            {!!d.notes && <KV k="Notes" v={d.notes} />}
            {!!d.review_note && <KV k="Review note" v={d.review_note} />}
          </Card>
          {d.status === 'submitted' && !d.can_review && <Muted style={{ marginBottom: 10 }}>You recorded this log (or cannot review it), so another supervisor or the PM must approve it.</Muted>}
          <Card>
            <H>Materials ({d.materials.length})</H>
            {d.materials.length === 0 && <Muted>None recorded.</Muted>}
            {d.materials.map((m, i) => <KV key={i} k={m.material_name} v={`${m.quantity} ${m.unit}`} />)}
          </Card>
          <Card>
            <H>Photos ({photos.filter((p) => p.kind === 'photo').length})</H>
            <ScrollView horizontal contentContainerStyle={{ gap: 8 }}>
              {photos.filter((p) => p.kind === 'photo').map((p) => (
                <Image key={p.id} source={{ uri: mediaUrl(p.url) }} style={{ width: 160, height: 160, borderRadius: 8, backgroundColor: C.surface2 }} />
              ))}
            </ScrollView>
            {photos.length === 0 && <Muted>No photos.</Muted>}
          </Card>
        </>
      )}
      <Modal visible={rejecting} transparent animationType="fade" onRequestClose={() => setRejecting(false)}>
        <View style={{ flex: 1, backgroundColor: 'rgba(0,0,0,.4)', justifyContent: 'center', padding: 20 }}>
          <Card>
            <H>Reject this log</H>
            <Muted style={{ marginBottom: 8 }}>The crew will see this reason.</Muted>
            <Input multiline autoFocus value={reason} onChangeText={setReason} placeholder="e.g. km does not match the route plan" />
            <Row style={{ marginTop: 12, justifyContent: 'flex-end' }}>
              <Button title="Cancel" onPress={() => setRejecting(false)} />
              <Button kind="danger" title="Reject log" disabled={!reason.trim()} onPress={() => { setRejecting(false); review('reject', reason.trim()); }} />
            </Row>
          </Card>
        </View>
      </Modal>
    </Screen>
  );
}
