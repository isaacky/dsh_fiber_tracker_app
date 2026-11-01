// Pass / Fail / N/A checklist with a remark and photos per item. Used for pre-commissioning,
// commissioning and preventive-maintenance visits. Big buttons for tablets.
import { Pressable, Text, View, useWindowDimensions } from 'react-native';
import { C, Input, Muted } from '../ui';
import PhotoStrip from './PhotoStrip';

const OPTS = [['pass', 'Pass', C.good], ['fail', 'Fail', C.bad], ['na', 'N/A', C.text2]];

/** answers: { [itemId]: { result, remark, photos: [] } } */
export default function Checklist({ items, answers, onChange, requirePhotoOnFail = true }) {
  const { width } = useWindowDimensions();
  const wide = width >= 720;
  const set = (id, patch) => onChange({ ...answers, [id]: { ...answers[id], ...patch } });
  let section = null;
  return (
    <View>
      {items.map((it, n) => {
        const a = answers[it.id] || {};
        const head = it.section && it.section !== section ? (section = it.section) : null;
        return (
          <View key={it.id}>
            {head && <Text style={{ marginTop: 16, marginBottom: 6, color: C.muted, fontWeight: '700', letterSpacing: 0.5, textTransform: 'uppercase', fontSize: 12 }}>{head}</Text>}
            <View style={{ backgroundColor: C.surface, borderRadius: 10, borderWidth: 1, borderColor: a.result === 'fail' ? C.bad : C.line, padding: 12, marginBottom: 8 }}>
              <View style={{ flexDirection: wide ? 'row' : 'column', gap: 10, alignItems: wide ? 'center' : 'stretch' }}>
                <Text style={{ flex: 1, fontSize: 16, color: C.text }}>{n + 1}. {it.text}</Text>
                <View style={{ flexDirection: 'row', gap: 6 }}>
                  {OPTS.map(([v, l, col]) => {
                    const on = a.result === v;
                    return (
                      <Pressable key={v} onPress={() => set(it.id, { result: v })} accessibilityRole="radio" accessibilityState={{ selected: on }}
                        style={{ minWidth: 76, paddingVertical: 12, paddingHorizontal: 10, borderRadius: 9, borderWidth: 2, borderColor: on ? col : C.line, backgroundColor: on ? col : C.surface, alignItems: 'center', flexGrow: wide ? 0 : 1 }}>
                        <Text style={{ color: on ? '#fff' : C.text2, fontWeight: '700', fontSize: 15 }}>{l}</Text>
                      </Pressable>
                    );
                  })}
                </View>
              </View>
              {(a.result === 'fail' || a.remark || a.showRemark) && (
                <Input style={{ marginTop: 10 }} value={a.remark || ''} onChangeText={(t) => set(it.id, { remark: t })}
                  placeholder={a.result === 'fail' ? 'What is wrong? (required)' : 'Remark'} />
              )}
              {(a.result === 'fail' || (a.photos || []).length > 0) && (
                <View style={{ marginTop: 10 }}>
                  <PhotoStrip compact photos={a.photos || []} onChange={(p) => set(it.id, { photos: p })} label={requirePhotoOnFail && a.result === 'fail' ? 'Photo of the problem' : 'Photo'} max={4} />
                </View>
              )}
              {a.result && a.result !== 'fail' && !a.remark && !a.showRemark && (
                <Pressable onPress={() => set(it.id, { showRemark: true })} style={{ marginTop: 6 }}><Muted>+ remark / photo</Muted></Pressable>
              )}
              {a.showRemark && a.result !== 'fail' && !(a.photos || []).length && (
                <View style={{ marginTop: 8 }}><PhotoStrip compact photos={[]} onChange={(p) => set(it.id, { photos: p })} label="Photo" max={4} /></View>
              )}
            </View>
          </View>
        );
      })}
    </View>
  );
}

export function checklistProblems(items, answers) {
  const missing = items.filter((i) => !answers[i.id]?.result).length;
  if (missing) return `${missing} item${missing === 1 ? '' : 's'} not answered yet.`;
  const noRemark = items.find((i) => answers[i.id]?.result === 'fail' && !(answers[i.id]?.remark || '').trim());
  if (noRemark) return `Add a remark for the failed item: "${noRemark.text}"`;
  return null;
}
