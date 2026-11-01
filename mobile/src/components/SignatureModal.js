// Full-screen signature capture (no scrolling underneath, so strokes are not interrupted).
// Saves pen strokes as points; the web app redraws them.
import { useEffect, useRef, useState } from 'react';
import { Modal, PanResponder, Text, View } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';
import { Button, C, Input, Label, Row } from '../ui';

function Pad({ strokes, setStrokes }) {
  const ref = useRef(strokes);
  ref.current = strokes;
  const r = (n) => Math.round(n * 10) / 10;
  const pan = useRef(PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: () => true,
    onPanResponderTerminationRequest: () => false,
    onPanResponderGrant: (e) => {
      const { locationX, locationY } = e.nativeEvent;
      ref.current = [...ref.current, [[r(locationX), r(locationY)]]];
      setStrokes(ref.current);
    },
    onPanResponderMove: (e) => {
      const { locationX, locationY } = e.nativeEvent;
      const all = ref.current;
      if (!all.length) return;
      const last = all[all.length - 1];
      ref.current = [...all.slice(0, -1), [...last, [r(locationX), r(locationY)]]];
      setStrokes(ref.current);
    },
  })).current;
  return (
    <View {...pan.panHandlers} style={{ height: 260, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: C.line }}>
      <Svg width="100%" height="100%" pointerEvents="none">
        {strokes.map((st, i) => (
          <Polyline key={i} points={st.map((p) => p.join(',')).join(' ')} fill="none" stroke="#111" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
        ))}
      </Svg>
      {strokes.length === 0 && <Text pointerEvents="none" style={{ position: 'absolute', alignSelf: 'center', top: 115, color: C.muted }}>Sign here</Text>}
    </View>
  );
}

/** value: {strokes, name} | null */
export default function SignatureModal({ visible, title, defaultName, onDone, onCancel }) {
  const [strokes, setStrokes] = useState([]);
  const [name, setName] = useState(defaultName || '');
  useEffect(() => { if (visible) { setName(defaultName || ''); setStrokes([]); } }, [visible, defaultName]);
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onCancel} supportedOrientations={['portrait', 'landscape']}>
      <View style={{ flex: 1, backgroundColor: C.bg, padding: 16, paddingTop: 44, maxWidth: 900, width: '100%', alignSelf: 'center' }}>
        <Text style={{ fontSize: 20, fontWeight: '700', marginBottom: 12 }}>{title}</Text>
        <Label>Full name</Label>
        <Input value={name} onChangeText={setName} placeholder="Name of the person signing" />
        <View style={{ height: 14 }} />
        <Pad strokes={strokes} setStrokes={setStrokes} />
        <Row style={{ marginTop: 14, justifyContent: 'flex-end' }}>
          <Button title="Clear" onPress={() => setStrokes([])} />
          <Button title="Cancel" onPress={onCancel} />
          <Button kind="primary" title="Save signature" disabled={!strokes.length || !name.trim()} onPress={() => { onDone({ strokes, name: name.trim() }); setStrokes([]); }} />
        </Row>
      </View>
    </Modal>
  );
}
