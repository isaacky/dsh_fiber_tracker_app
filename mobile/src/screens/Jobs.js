import { useState } from 'react';
import { Text } from 'react-native';
import { useApp } from '../context';
import { Badge, C, Card, Muted, Row, Screen, Segmented } from '../ui';
import { dueText, localDate, when } from '../util';

export const PRIO_TONE = { p1: 'bad', p2: 'warn', p3: 'info', p4: 'muted' };
export const STATUS_TONE = { open: 'bad', assigned: 'warn', en_route: 'info', on_site: 'info', resolved: 'good', closed: 'good', cancelled: 'muted' };

export default function Jobs() {
  const { data, nav, user } = useApp();
  const [tab, setTab] = useState('tickets');
  const tickets = (data.tickets || []).slice().sort((a, b) => (a.priority === b.priority ? new Date(a.restore_due) - new Date(b.restore_due) : a.priority.localeCompare(b.priority)));
  const visits = data.visits || [];
  const today = localDate();
  return (
    <Screen title="My maintenance jobs" subtitle={`Downloaded ${when(data.fetched_at)}`} onBack={nav.pop}>
      <Segmented value={tab} onChange={setTab} options={[{ value: 'tickets', label: `Fault tickets (${tickets.length})` }, { value: 'visits', label: `Preventive (${visits.length})` }]} />
      <Text style={{ height: 10 }} />
      {tab === 'tickets' && (tickets.length === 0 ? <Muted>No tickets assigned to you.</Muted> : tickets.map((t) => {
        const d = dueText(t.restore_due, t.resolved_at);
        return (
          <Card key={t.id} onPress={() => nav.push('ticket', { id: t.id })} style={{ borderLeftWidth: 5, borderLeftColor: { p1: C.bad, p2: C.warn, p3: C.info, p4: C.line }[t.priority] }}>
            <Row>
              <Badge text={t.priority.toUpperCase()} tone={PRIO_TONE[t.priority]} />
              <Badge text={t.status_label} tone={STATUS_TONE[t.status]} />
              {t.assigned_to !== user.id && <Badge text={t.assigned_to ? `for ${t.assigned_to_name}` : 'Unassigned'} tone="muted" />}
              <Muted style={{ flex: 1, textAlign: 'right' }}>{t.number}</Muted>
            </Row>
            <Text style={{ fontSize: 17, fontWeight: '600', marginTop: 6 }}>{t.title}</Text>
            <Muted>{t.hub_name} · {t.county}{t.institution_name ? ` · ${t.institution_name}` : ''}</Muted>
            <Row style={{ marginTop: 6 }}><Muted>Restore:</Muted><Badge text={d.text} tone={d.tone} /></Row>
          </Card>
        );
      }))}
      {tab === 'visits' && (visits.length === 0 ? <Muted>No preventive visits due in the next 30 days.</Muted> : visits.map((v) => (
        <Card key={v.id} onPress={() => nav.push('visit', { id: v.id })}>
          <Row>
            <Badge text={v.due_date < today ? 'Overdue' : v.due_date === today ? 'Due today' : `Due ${v.due_date}`} tone={v.due_date < today ? 'bad' : v.due_date === today ? 'warn' : 'info'} />
            {!v.assigned_to && <Badge text="Unassigned" tone="muted" />}
          </Row>
          <Text style={{ fontSize: 17, fontWeight: '600', marginTop: 6 }}>{v.plan_name}</Text>
          <Muted>{v.hub_name} · {v.county}</Muted>
        </Card>
      )))}
    </Screen>
  );
}
