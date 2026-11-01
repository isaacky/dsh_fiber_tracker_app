import { Image, Pressable, ScrollView, Text, View } from 'react-native';
import { takePhoto } from '../media';
import { Button, C, Muted } from '../ui';

/** Shows photos taken for a record; "Take photo" opens the camera. photos: [{uri, data, ...}] */
export default function PhotoStrip({ photos, onChange, max = 8, label = 'Take photo', compact }) {
  const add = async () => {
    const p = await takePhoto();
    if (p) onChange([...photos, p]);
  };
  return (
    <View>
      {photos.length > 0 && (
        <ScrollView horizontal style={{ marginBottom: 8 }} contentContainerStyle={{ gap: 8 }}>
          {photos.map((p, i) => (
            <View key={i}>
              <Image source={{ uri: p.uri || `data:image/jpeg;base64,${p.data}` }} style={{ width: compact ? 72 : 110, height: compact ? 72 : 110, borderRadius: 8, backgroundColor: C.surface2 }} />
              <Pressable onPress={() => onChange(photos.filter((_, j) => j !== i))} hitSlop={8}
                style={{ position: 'absolute', top: 4, right: 4, backgroundColor: 'rgba(0,0,0,.6)', borderRadius: 12, width: 24, height: 24, alignItems: 'center', justifyContent: 'center' }}
                accessibilityLabel="Remove photo">
                <Text style={{ color: '#fff', fontWeight: '700' }}>×</Text>
              </Pressable>
              {p.latitude ? <Text style={{ position: 'absolute', bottom: 4, left: 4, color: '#fff', fontSize: 10, backgroundColor: 'rgba(0,0,0,.5)', paddingHorizontal: 4, borderRadius: 4 }}>GPS</Text> : null}
            </View>
          ))}
        </ScrollView>
      )}
      {photos.length < max
        ? <Button small={compact} title={`📷  ${label}${photos.length ? ` (${photos.length})` : ''}`} onPress={add} />
        : <Muted>Maximum {max} photos.</Muted>}
    </View>
  );
}
