// Shared look & feel: high-contrast light theme (readable outdoors), large touch targets.
import { useMemo, useState } from 'react';
import {
  ActivityIndicator, FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, ToastAndroid, View,
} from 'react-native';

export const C = {
  bg: '#f4f3ef', surface: '#ffffff', surface2: '#f0efea', line: '#dedbd2', text: '#121211', text2: '#4a4946', muted: '#77756f',
  accent: '#0f6b5c', accentSoft: '#dcefe9', good: '#0a7f0a', warn: '#b07a00', bad: '#c62f2f', info: '#2a6fc4',
};

export function toast(msg) { ToastAndroid.show(msg, ToastAndroid.LONG); }

export function Screen({ title, subtitle, onBack, right, children, scroll = true, footer }) {
  const Body = scroll ? ScrollView : View;
  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={s.header}>
        {onBack && <Pressable onPress={onBack} hitSlop={12} style={s.back} accessibilityLabel="Back"><Text style={s.backText}>‹</Text></Pressable>}
        <View style={{ flex: 1 }}>
          <Text style={s.title} numberOfLines={1}>{title}</Text>
          {!!subtitle && <Text style={s.subtitle} numberOfLines={1}>{subtitle}</Text>}
        </View>
        {right}
      </View>
      <Body style={{ flex: 1 }} contentContainerStyle={scroll ? s.body : undefined} keyboardShouldPersistTaps="handled">
        {scroll ? <View style={s.inner}>{children}</View> : children}
      </Body>
      {footer && <View style={s.footer}>{footer}</View>}
    </View>
  );
}

export function Button({ title, onPress, kind = 'default', disabled, small, style, busy }) {
  const k = { primary: [s.btnPri, s.btnPriText], danger: [s.btnDanger, s.btnDangerText], default: [s.btn, s.btnText] }[kind];
  return (
    <Pressable onPress={onPress} disabled={disabled || busy} accessibilityRole="button"
      style={({ pressed }) => [k[0], small && s.btnSmall, (disabled || busy) && { opacity: 0.45 }, pressed && { opacity: 0.75 }, style]}>
      {busy ? <ActivityIndicator color={kind === 'primary' ? '#fff' : C.accent} /> : <Text style={[k[1], small && { fontSize: 14 }]}>{title}</Text>}
    </Pressable>
  );
}

export function Card({ children, style, onPress }) {
  const inner = <View style={[s.card, style]}>{children}</View>;
  return onPress ? <Pressable onPress={onPress} style={({ pressed }) => pressed && { opacity: 0.8 }}>{inner}</Pressable> : inner;
}

export function Label({ children }) { return <Text style={s.label}>{children}</Text>; }
export function Muted({ children, style }) { return <Text style={[s.muted, style]}>{children}</Text>; }
export function H({ children, style }) { return <Text style={[s.h, style]}>{children}</Text>; }

export function Field({ label, children, hint }) {
  return (
    <View style={{ marginBottom: 14 }}>
      <Label>{label}</Label>
      {children}
      {!!hint && <Muted style={{ marginTop: 4 }}>{hint}</Muted>}
    </View>
  );
}

export function Input(props) {
  return <TextInput placeholderTextColor={C.muted} {...props} style={[s.input, props.multiline && { minHeight: 80, textAlignVertical: 'top' }, props.style]} />;
}

export function Segmented({ options, value, onChange, wrap }) {
  return (
    <View style={[s.seg, wrap && { flexWrap: 'wrap' }]}>
      {options.map((o) => {
        const on = String(o.value) === String(value);
        return (
          <Pressable key={String(o.value)} onPress={() => onChange(o.value)} style={[s.segBtn, on && s.segOn, wrap && { flexGrow: 1 }]} accessibilityState={{ selected: on }}>
            <Text style={[s.segText, on && { color: '#fff', fontWeight: '700' }]}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const TONES = { good: [C.good, '#e3f4e3'], warn: [C.warn, '#fbf0d4'], bad: [C.bad, '#fbe3e3'], info: [C.info, '#e2ecf9'], muted: [C.text2, C.surface2] };
export function Badge({ text, tone = 'muted' }) {
  const [fg, bg] = TONES[tone] || TONES.muted;
  return <View style={[s.badge, { backgroundColor: bg }]}><Text style={{ color: fg, fontWeight: '700', fontSize: 12 }}>{text}</Text></View>;
}

/** Tap to open a full-screen searchable list. options: [{value, label, sub}] */
export function SearchPicker({ value, options, onChange, placeholder = 'Choose…', title = 'Choose', disabled }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const selected = options.find((o) => String(o.value) === String(value ?? ''));
  const list = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return words.length ? options.filter((o) => words.every((w) => `${o.label} ${o.sub || ''}`.toLowerCase().includes(w))) : options;
  }, [q, options]);
  return (
    <>
      <Pressable onPress={() => !disabled && setOpen(true)} style={[s.input, s.pickerBox, disabled && { opacity: 0.5 }]} accessibilityRole="button">
        <Text style={{ color: selected ? C.text : C.muted, fontSize: 16, flex: 1 }} numberOfLines={1}>{selected ? selected.label : placeholder}</Text>
        <Text style={{ color: C.muted, fontSize: 16 }}>▾</Text>
      </Pressable>
      <Modal visible={open} animationType="slide" onRequestClose={() => setOpen(false)}>
        <View style={{ flex: 1, backgroundColor: C.bg }}>
          <View style={s.header}>
            <Pressable onPress={() => setOpen(false)} hitSlop={12} style={s.back}><Text style={s.backText}>‹</Text></Pressable>
            <Text style={[s.title, { flex: 1 }]}>{title}</Text>
          </View>
          <View style={{ padding: 12 }}>
            <Input autoFocus value={q} onChangeText={setQ} placeholder="Type to search…" />
          </View>
          <FlatList
            data={list} keyExtractor={(o) => String(o.value)} keyboardShouldPersistTaps="handled"
            ListEmptyComponent={<Muted style={{ padding: 16 }}>No matches.</Muted>}
            renderItem={({ item }) => (
              <Pressable onPress={() => { onChange(item.value); setOpen(false); setQ(''); }} style={({ pressed }) => [s.option, pressed && { backgroundColor: C.surface2 }]}>
                <Text style={{ fontSize: 16, color: String(item.value) === String(value) ? C.accent : C.text, fontWeight: String(item.value) === String(value) ? '700' : '400' }}>{item.label}</Text>
                {!!item.sub && <Muted>{item.sub}</Muted>}
              </Pressable>
            )}
          />
        </View>
      </Modal>
    </>
  );
}

export function Row({ children, style }) { return <View style={[{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }, style]}>{children}</View>; }

export function KV({ k, v }) {
  return (
    <View style={{ flexDirection: 'row', paddingVertical: 6, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: C.line }}>
      <Text style={{ color: C.muted, width: 130 }}>{k}</Text>
      <Text style={{ color: C.text, flex: 1 }}>{v ?? '—'}</Text>
    </View>
  );
}

export const s = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 14, paddingTop: 44, paddingBottom: 12, backgroundColor: C.accent },
  back: { paddingRight: 6 },
  backText: { color: '#fff', fontSize: 32, lineHeight: 34, fontWeight: '300' },
  title: { color: '#fff', fontSize: 19, fontWeight: '700' },
  subtitle: { color: '#d7efe9', fontSize: 13 },
  body: { padding: 14, paddingBottom: 40, alignItems: 'center' },
  inner: { width: '100%', maxWidth: 900 },
  footer: { padding: 12, backgroundColor: C.surface, borderTopWidth: 1, borderColor: C.line },
  card: { backgroundColor: C.surface, borderRadius: 12, padding: 14, borderWidth: 1, borderColor: C.line, marginBottom: 10 },
  h: { fontSize: 17, fontWeight: '700', color: C.text, marginBottom: 6 },
  label: { fontSize: 14, fontWeight: '600', color: C.text2, marginBottom: 6 },
  muted: { color: C.muted, fontSize: 13 },
  input: { backgroundColor: C.surface, borderWidth: 1, borderColor: C.line, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 11, fontSize: 16, color: C.text },
  pickerBox: { flexDirection: 'row', alignItems: 'center' },
  btn: { backgroundColor: C.surface, borderWidth: 1, borderColor: C.line, borderRadius: 10, paddingVertical: 13, paddingHorizontal: 16, alignItems: 'center' },
  btnText: { color: C.text, fontSize: 16, fontWeight: '600' },
  btnPri: { backgroundColor: C.accent, borderRadius: 10, paddingVertical: 14, paddingHorizontal: 16, alignItems: 'center' },
  btnPriText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  btnDanger: { backgroundColor: C.surface, borderWidth: 1, borderColor: C.bad, borderRadius: 10, paddingVertical: 13, paddingHorizontal: 16, alignItems: 'center' },
  btnDangerText: { color: C.bad, fontSize: 16, fontWeight: '700' },
  btnSmall: { paddingVertical: 8, paddingHorizontal: 12 },
  seg: { flexDirection: 'row', borderWidth: 1, borderColor: C.line, borderRadius: 10, overflow: 'hidden', backgroundColor: C.surface },
  segBtn: { paddingVertical: 11, paddingHorizontal: 12, alignItems: 'center', justifyContent: 'center', flexGrow: 1 },
  segOn: { backgroundColor: C.accent },
  segText: { color: C.text2, fontSize: 15 },
  badge: { borderRadius: 99, paddingHorizontal: 8, paddingVertical: 3, alignSelf: 'flex-start' },
  option: { paddingHorizontal: 16, paddingVertical: 14, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: C.line, backgroundColor: C.surface },
});
