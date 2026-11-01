// Camera + GPS helpers. Photos are resized/compressed on the phone (about 200–400 KB) so they
// upload on weak networks, and kept as base64 in SQLite until sent.
import * as ImageManipulator from 'expo-image-manipulator';
import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import { Alert } from 'react-native';

const MAX_SIDE = 1600;

const withTimeout = (p, ms) => Promise.race([p, new Promise((resolve) => setTimeout(() => resolve(null), ms))]);

export async function currentLocation({ timeoutMs = 15000 } = {}) {
  try {
    const perm = await Location.requestForegroundPermissionsAsync();
    if (perm.status !== 'granted') return null;
    const fresh = await withTimeout(Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }), timeoutMs);
    const pos = fresh || (await Location.getLastKnownPositionAsync({ maxAge: 10 * 60 * 1000 }));
    if (!pos) return null;
    return { latitude: pos.coords.latitude, longitude: pos.coords.longitude, accuracy: Math.round(pos.coords.accuracy || 0) };
  } catch {
    return null;
  }
}

async function shrink(uri, width, height) {
  const resize = width >= height ? (width > MAX_SIDE ? { width: MAX_SIDE } : null) : (height > MAX_SIDE ? { height: MAX_SIDE } : null);
  const opts = { compress: 0.6, format: ImageManipulator.SaveFormat.JPEG, base64: true };
  // Newer Expo SDKs: contextual API. Older: manipulateAsync. Support both.
  if (ImageManipulator.ImageManipulator && typeof ImageManipulator.ImageManipulator.manipulate === 'function') {
    const ctx = ImageManipulator.ImageManipulator.manipulate(uri);
    if (resize) ctx.resize(resize);
    const img = await ctx.renderAsync();
    const out = await img.saveAsync(opts);
    return out.base64;
  }
  const out = await ImageManipulator.manipulateAsync(uri, resize ? [{ resize }] : [], opts);
  return out.base64;
}

/** Opens the camera. Returns { uri, data (base64 JPEG), taken_at, latitude, longitude } or null. */
export async function takePhoto() {
  const perm = await ImagePicker.requestCameraPermissionsAsync();
  if (!perm.granted) {
    Alert.alert('Camera permission needed', 'Allow camera access for Fibre Field in the phone settings.');
    return null;
  }
  const res = await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.5, base64: true, exif: false });
  if (res.canceled || !res.assets?.length) return null;
  const a = res.assets[0];
  let data = null;
  try { data = await shrink(a.uri, a.width || 0, a.height || 0); } catch { data = null; }
  if (!data) data = a.base64; // fallback: camera's own compressed JPEG
  if (!data) { Alert.alert('Photo not saved', 'The photo could not be processed. Please try again.'); return null; }
  const loc = await currentLocation({ timeoutMs: 4000 });
  return { uri: a.uri, data, taken_at: new Date().toISOString(), latitude: loc?.latitude ?? null, longitude: loc?.longitude ?? null };
}
