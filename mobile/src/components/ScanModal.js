// Full-screen barcode / QR scanner for serial numbers.
//
// Equipment labels carry several barcodes (serial, MAC, part number, EAN). Everything the camera reads
// is listed with what it looks like, best guess first, and the crew taps the serial. If a scanned code
// matches a unit we already expect (`known`), it is used straight away.
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useEffect, useRef, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, Vibration, View } from 'react-native';
import { candidates, cleanSerial, serialKey } from '../serial';
import { Button, C, Input, Muted, Row } from '../ui';

const TYPES = ['code128', 'code39', 'code93', 'qr', 'datamatrix', 'ean13', 'ean8', 'upc_a', 'itf14', 'pdf417', 'codabar'];
const KIND_COLOR = { gpon: C.good, serial: C.accent, ean: C.warn, mac: C.muted, other: C.muted };

/**
 * visible, title, onClose, onScan(value)
 * known: optional [{key, label}] — a scan matching one of these is accepted immediately
 */
export default function ScanModal({ visible, title = 'Scan serial number', onClose, onScan, known = [] }) {
  const [perm, requestPerm] = useCameraPermissions();
  const [found, setFound] = useState([]);
  const [torch, setTorch] = useState(false);
  const [typed, setTyped] = useState('');
  const [manual, setManual] = useState(false);
  const seen = useRef(new Set());
  const done = useRef(false);

  useEffect(() => {
    if (!visible) return;
    setFound([]); setTyped(''); setManual(false); setTorch(false);
    seen.current = new Set();
    done.current = false;
    if (perm && !perm.granted && perm.canAskAgain) requestPerm();
  }, [visible]); // eslint-disable-line react-hooks/exhaustive-deps

  const finish = (value) => {
    if (done.current) return;
    done.current = true;
    onScan(cleanSerial(value));
  };

  const onBarcode = ({ data }) => {
    if (!data || seen.current.has(data) || done.current) return;
    seen.current.add(data);
    const list = candidates(data);
    const match = list.find((c) => known.some((k) => k.key === serialKey(c.value)));
    Vibration.vibrate(40);
    if (match) { finish(match.value); return; }
    setFound((prev) => {
      const merged = [...prev];
      list.forEach((c) => { if (!merged.some((m) => serialKey(m.value) === serialKey(c.value))) merged.push(c); });
      return merged.sort((a, b) => b.score - a.score).slice(0, 8);
    });
  };

  const noCamera = perm && !perm.granted;
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} supportedOrientations={['portrait', 'landscape']}>
      <View style={{ flex: 1, backgroundColor: '#000' }}>
        <View style={{ paddingTop: 40, paddingHorizontal: 16, paddingBottom: 10, backgroundColor: C.accent }}>
          <Text style={{ color: '#fff', fontSize: 19, fontWeight: '700' }}>{title}</Text>
          <Text style={{ color: '#ffffffcc', marginTop: 2 }}>Point at the barcode or QR code on the label. Hold steady about 15 cm away.</Text>
        </View>

        {!manual && !noCamera && perm?.granted && (
          <View style={{ flex: 1 }}>
            <CameraView style={{ flex: 1 }} facing="back" enableTorch={torch} autofocus="on"
              barcodeScannerSettings={{ barcodeTypes: TYPES }} onBarcodeScanned={visible ? onBarcode : undefined} />
            <View pointerEvents="none" style={{ position: 'absolute', left: '10%', right: '10%', top: '30%', height: '22%', borderWidth: 3, borderColor: '#ffffffd0', borderRadius: 12 }} />
          </View>
        )}
        {!manual && noCamera && (
          <View style={{ flex: 1, padding: 24, justifyContent: 'center', backgroundColor: C.bg }}>
            <Text style={{ fontSize: 16, color: C.text, marginBottom: 12 }}>The app is not allowed to use the camera.</Text>
            {perm.canAskAgain ? <Button kind="primary" title="Allow camera" onPress={requestPerm} />
              : <Muted>Allow the camera for Fibre Field in the phone's Settings → Apps, or type the serial instead.</Muted>}
          </View>
        )}
        {manual && (
          <View style={{ flex: 1, padding: 16, backgroundColor: C.bg }}>
            <Text style={{ fontSize: 16, color: C.text, marginBottom: 8 }}>Type the serial number exactly as printed on the label.</Text>
            <Input autoFocus autoCapitalize="characters" autoCorrect={false} value={typed} onChangeText={setTyped} placeholder="e.g. HWTC1A2B3C4D" />
            <Button style={{ marginTop: 12 }} kind="primary" title="Use this serial" disabled={cleanSerial(typed).length < 4} onPress={() => finish(typed)} />
          </View>
        )}

        <View style={{ backgroundColor: C.bg, padding: 12, maxHeight: '42%' }}>
          {!manual && (found.length
            ? <Muted style={{ marginBottom: 6 }}>Tap the serial number{found.length > 1 ? ' (labels have several barcodes)' : ''}:</Muted>
            : <Muted style={{ marginBottom: 6 }}>{perm?.granted ? 'Looking for a barcode…' : ''}</Muted>)}
          <ScrollView keyboardShouldPersistTaps="handled">
            {!manual && found.map((c, i) => (
              <Pressable key={c.value} onPress={() => finish(c.value)} accessibilityRole="button"
                style={{ padding: 12, borderRadius: 10, marginBottom: 6, backgroundColor: i === 0 && c.score >= 2 ? '#e7f4ef' : C.surface, borderWidth: 1, borderColor: i === 0 && c.score >= 2 ? C.good : C.line }}>
                <Text style={{ fontSize: 18, fontWeight: '700', color: c.score ? C.text : C.muted, fontFamily: 'monospace' }}>{c.value}</Text>
                <Text style={{ color: KIND_COLOR[c.kind] || C.muted, marginTop: 2 }}>{c.label}{i === 0 && c.score >= 2 ? ' · most likely' : ''}</Text>
              </Pressable>
            ))}
          </ScrollView>
          <Row style={{ marginTop: 6 }}>
            {!manual && perm?.granted && <Button small title={torch ? 'Torch off' : 'Torch'} onPress={() => setTorch(!torch)} />}
            <Button small title={manual ? 'Use camera' : 'Type it instead'} onPress={() => setManual(!manual)} />
            <View style={{ flex: 1 }} />
            <Button small title="Cancel" onPress={onClose} />
          </Row>
        </View>
      </View>
    </Modal>
  );
}
