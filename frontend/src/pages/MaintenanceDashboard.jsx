import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApi } from '../api.js';
import Chart from '../components/Chart.jsx';
import { axisStyle, base, theme } from '../components/chartTheme.js';
import { ErrorBox, fmt, Kpi, Loading, PageHead, Select, shortDate } from '../components/ui.jsx';
import { useRegions } from './Hubs.jsx';
import { duration } from './Maintenance.jsx';

export default function MaintenanceDashboard() {
  const navigate = useNavigate();
  const [days, setDays] = useState('30');
  const [region, setRegion] = useState('');
  const regions = useRegions('admin');
  const sla = useApi('/maintenance/sla/');
  const d = useApi('/maintenance/dashboard/', { days, admin_region: region });
  const t = useMemo(() => theme(), []);
  const S = d.data;

  const perDay = useMemo(() => S && {
    ...base(),
    tooltip: { ...base().tooltip, trigger: 'axis' },
    legend: { ...base().legend, data: ['Raised', 'Restored'] },
    grid: { ...base().grid, bottom: 36 },
    xAxis: { type: 'category', data: S.per_day.map((x) => shortDate(x.date)), ...axisStyle(), splitLine: { show: false } },
    yAxis: { type: 'value', minInterval: 1, ...axisStyle() },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 4, borderColor: t.line }],
    series: [
      { name: 'Raised', type: 'bar', data: S.per_day.map((x) => x.raised), itemStyle: { color: t.series[1] }, barMaxWidth: 14 },
      { name: 'Restored', type: 'bar', data: S.per_day.map((x) => x.restored), itemStyle: { color: t.series[0] }, barMaxWidth: 14 },
    ],
  }, [S, t]);

  const prio = useMemo(() => S && {
    ...base(),
    tooltip: { ...base().tooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { ...base().legend, data: ['Within target', 'Target missed'] },
    grid: { ...base().grid },
    xAxis: { type: 'value', minInterval: 1, ...axisStyle() },
    yAxis: { type: 'category', inverse: true, data: S.by_priority.map((x) => x.priority.toUpperCase()), ...axisStyle() },
    series: [
      { name: 'Within target', type: 'bar', stack: 'p', data: S.by_priority.map((x) => x.open - x.breached), itemStyle: { color: t.series[0] }, barWidth: 14 },
      { name: 'Target missed', type: 'bar', stack: 'p', data: S.by_priority.map((x) => x.breached), itemStyle: { color: t.crit }, barWidth: 14 },
    ],
  }, [S, t]);
  const prioEvents = useMemo(() => ({ click: (p) => navigate(`/maintenance?priority=${S.by_priority[p.dataIndex].priority}${p.seriesIndex === 1 ? '&breached=true' : ''}`) }), [S, navigate]);

  const causes = useMemo(() => S && S.root_causes.length > 0 && {
    ...base(),
    legend: { show: false },
    tooltip: { ...base().tooltip, trigger: 'item', formatter: (p) => `${p.name}: ${p.value} tickets` },
    grid: { ...base().grid, top: 8 },
    xAxis: { type: 'value', minInterval: 1, ...axisStyle() },
    yAxis: { type: 'category', inverse: true, data: S.root_causes.map((x) => x.label), ...axisStyle(), axisLabel: { color: t.text2, width: 170, overflow: 'truncate' } },
    series: [{ type: 'bar', data: S.root_causes.map((x) => x.count), itemStyle: { color: t.series[2], borderRadius: [0, 4, 4, 0] }, barWidth: 12, label: { show: true, position: 'right', color: t.text2 } }],
  }, [S, t]);

  return (
    <>
      <PageHead title="Maintenance overview" sub="Internal performance: response and restoration against targets, repeat faults and preventive maintenance">
        <Select value={region} onChange={setRegion} placeholder="All ICTA regions" options={regions} />
        <Select value={days} onChange={setDays} options={[{ value: '7', label: 'Last 7 days' }, { value: '30', label: 'Last 30 days' }, { value: '90', label: 'Last 90 days' }, { value: '365', label: 'Last 12 months' }]} />
      </PageHead>
      <ErrorBox error={d.error} />
      {!S ? <Loading what="maintenance figures" /> : (
        <>
          <div className="grid kpis">
            <Kpi label="Open tickets" value={S.open} foot={<Link to="/maintenance">{S.unassigned} unassigned →</Link>} />
            <Kpi label="Open past restoration target" value={S.breached_open} foot={<Link to="/maintenance?breached=true">View →</Link>} />
            <Kpi label="Restored within target" value={S.restore_sla_pct === null ? '—' : fmt(S.restore_sla_pct, 1)} unit={S.restore_sla_pct === null ? '' : '%'} pct={S.restore_sla_pct === null ? null : S.restore_sla_pct / 100} foot={`${S.resolved} restored in ${S.days} days`} />
            <Kpi label="On site within target" value={S.response_sla_pct === null ? '—' : fmt(S.response_sla_pct, 1)} unit={S.response_sla_pct === null ? '' : '%'} pct={S.response_sla_pct === null ? null : S.response_sla_pct / 100} />
            <Kpi label="Average time to restore" value={duration(S.mttr_minutes)} foot={`median ${duration(S.median_ttr_minutes)}`} />
            <Kpi label="Preventive visits done" value={S.pm_completion_pct === null ? '—' : fmt(S.pm_completion_pct, 0)} unit={S.pm_completion_pct === null ? '' : '%'} pct={S.pm_completion_pct === null ? null : S.pm_completion_pct / 100}
              foot={<Link to="/maintenance/preventive?status=overdue">{S.pm_done}/{S.pm_due} due · {S.pm_overdue} overdue →</Link>} />
          </div>
          <div className="grid cols2" style={{ marginTop: 14 }}>
            <div className="card"><h3>Tickets raised vs restored</h3><div className="hint">Per day · drag to zoom</div>{perDay && <Chart option={perDay} height={280} ariaLabel="Tickets raised and restored per day" />}</div>
            <div className="card"><h3>Open tickets by priority</h3><div className="hint">Red = already past restoration target · click to list</div>{prio && <Chart option={prio} onEvents={prioEvents} height={280} ariaLabel="Open tickets by priority" />}</div>
            <div className="card"><h3>Root causes</h3><div className="hint">Tickets restored in the period</div>{causes ? <Chart option={causes} height={280} ariaLabel="Root causes" /> : <div className="empty">No restored tickets in this period.</div>}</div>
            <div className="card">
              <h3>Repeat faults</h3><div className="hint">Hubs with 3 or more tickets in the last 90 days</div>
              {S.repeat_hubs.length === 0 ? <div className="empty">None — good.</div> : (
                <table><thead><tr><th>Hub</th><th className="r">Tickets</th></tr></thead>
                  <tbody>{S.repeat_hubs.map((r) => <tr key={r.hub}><td><Link to={`/hubs/${r.hub}`}>{r.name}</Link> <span className="mono muted small">{r.code}</span></td><td className="r num">{r.tickets}</td></tr>)}</tbody></table>
              )}
              <h3 style={{ marginTop: 16 }}>Open tickets by ICTA region</h3>
              {S.open_by_region.length === 0 ? <div className="muted small">No open tickets.</div> : (
                <table><tbody>{S.open_by_region.map((r) => <tr key={r.region}><td>{r.region}</td><td className="r num">{r.open}</td></tr>)}</tbody></table>
              )}
            </div>
          </div>
          {sla.data && (
            <div className="card" style={{ marginTop: 14 }}>
              <h3>Targets (SLA)</h3><div className="hint">Response = report to technician on site. Restoration = report to service restored. Edit in Settings.</div>
              <table><thead><tr><th>Priority</th><th className="r">Response</th><th className="r">Restoration</th></tr></thead>
                <tbody>{sla.data.map((x) => <tr key={x.id}><td>{x.priority_label}</td><td className="r num">{duration(x.response_minutes)}</td><td className="r num">{duration(x.restore_minutes)}</td></tr>)}</tbody></table>
            </div>
          )}
        </>
      )}
    </>
  );
}
