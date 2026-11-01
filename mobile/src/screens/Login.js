import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';
import { getServer, login, setServer } from '../api';
import { APP_VERSION, DEFAULT_SERVER } from '../config';
import { fetchBootstrap } from '../sync';
import { Button, C, Field, Input, Muted, Screen } from '../ui';

export default function Login({ onDone }) {
  const [server, setSrv] = useState(getServer() || DEFAULT_SERVER);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { if (getServer()) setSrv(getServer()); }, []);

  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      await setServer(server);
      await login(username.trim(), password);
      await fetchBootstrap(); // downloads hubs, materials, checklists and jobs for offline use
      await onDone();
    } catch (e) {
      setError(e.message);
    }
    setBusy(false);
  };

  return (
    <Screen title="Fibre Field" subtitle="ICTA National Fibre Programme">
      <View style={{ marginTop: 10 }}>
        <Field label="Server address" hint="Ask your project manager. While testing on Wi-Fi use your computer's IP, e.g. http://192.168.1.20:8000">
          <Input value={server} onChangeText={setSrv} autoCapitalize="none" autoCorrect={false} keyboardType="url" />
        </Field>
        <Field label="Username">
          <Input value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} />
        </Field>
        <Field label="Password">
          <Input value={password} onChangeText={setPassword} secureTextEntry onSubmitEditing={submit} />
        </Field>
        {!!error && <Text style={{ color: C.bad, marginBottom: 12 }}>{error}</Text>}
        <Button kind="primary" title="Sign in" onPress={submit} busy={busy} disabled={!username || !password || !server} />
        <Muted style={{ marginTop: 16 }}>You need to be online the first time you sign in. After that the app works offline and sends your work when there is signal. Forgot your password? Use “Forgot password” on the website.</Muted>
        <Muted style={{ marginTop: 8 }}>App version {APP_VERSION}</Muted>
      </View>
    </Screen>
  );
}
