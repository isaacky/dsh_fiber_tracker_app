import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApi } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import Chart from '../components/Chart.jsx';
import { axisStyle, base, coreColor, theme } from '../components/chartTheme.js';
import HubMap from '../components/HubMap.jsx';
import RegionStats from '../components/RegionStats.jsx';
import {
  CORES, coreLabel, ErrorBox, fmt, Kpi, Loading, moneyShort, PageHead, Pager, Pill, Select, shortDate, useClientPage,
} from '../components/ui.jsx';
import { useRegions } from './Hubs.jsx';

function sumInvoices(inv, statuses) {
  return statuses.reduce((s, k) => s + (inv?.[k]?.total || 0), 0);
}

export default function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [filters, setFilters] = useState({ admin_region: '', kplc_region: '', subcontractor: '' });
  const [regionKind, setRegionKind] = useState('admin');
  const [days, setDays] = useState('60');
  const canCost = user.can_see_costs;
  const isSub = user.effective_role === 'subcontractor';

  const adminRegions = useRegions('admin');
  const kplcRegions = useRegions('kplc');
  const mapRoles = hasRole(user, 'pm', 'icta');
  const hubMap = useApi(mapRoles ? '/hubs/map/' : null, filters);
  const [showRoutes, setShowRoutes] = useState(true);
  const routeLines = useApi(mapRoles && showRoutes ? '/routes/map/' : null, filters);
  const subs = useApi(isSub ? null : '/subcontractors/');
  const summary = useApi('/dashboard/summary/', filters);
  const daily = useApi('/dashboard/daily/', { ...filters, days });
  const byRegion = useApi(mapRoles ? null : '/dashboard/progress/', { ...filters, group: regionKind === 'kplc' ? 'kplc_region' : 'admin_region' });
  const bySub = useApi(isSub ? null : '/dashboard/progress/', { ...filters, group: 'subcontractor' });
  const byCore = useApi('/dashboard/progress/', { ...filters, group: 'core' });
  const pipeline = useApi('/dashboard/pipeline/', filters);
  const costs = useApi(canCost ? '/dashboard/costs/' : null, filters);

  const t = useMemo(() => theme(), []);
  const S = summary.data;

  const dailyOpt = useMemo(() => {
    const d = daily.data;
    if (!d) return null;
    return {
      ...base(),
      tooltip: { ...base().tooltip, trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => `${fmt(v, 2)} km` },
      legend: { ...base().legend, data: CORES.map(coreLabel) },
      grid: { ...base().grid, bottom: 36 },
      xAxis: { type: 'category', data: d.dates.map(shortDate), ...axisStyle(), splitLine: { show: false } },
      yAxis: { type: 'value', name: 'km', nameTextStyle: { color: t.muted }, ...axisStyle() },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 4, borderColor: t.line }],
      series: CORES.map((c) => ({
        name: coreLabel(c), type: 'bar', stack: 'km', data: d.cores[String(c)], barMaxWidth: 22,
        itemStyle: { color: coreColor(c), borderColor: t.surface, borderWidth: 1 }, emphasis: { focus: 'series' },
      })),
    };
  }, [daily.data, t]);

  const dailyEvents = useMemo(() => ({
    click: (p) => {
      const date = daily.data?.dates[p.dataIndex];
      if (date) navigate(`/logs?date_from=${date}&date_to=${date}`);
    },
  }), [daily.data, navigate]);

  const manpowerOpt = useMemo(() => {
    const d = daily.data;
    if (!d) return null;
    return {
      ...base(),
      tooltip: { ...base().tooltip, trigger: 'axis' },
      legend: { ...base().legend, data: ['Casuals', 'Subcontractor staff'] },
      grid: { ...base().grid, bottom: 36 },
      xAxis: { type: 'category', data: d.dates.map(shortDate), boundaryGap: false, ...axisStyle(), splitLine: { show: false } },
      yAxis: { type: 'value', name: 'people', nameTextStyle: { color: t.muted }, ...axisStyle() },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 4, borderColor: t.line }],
      series: [
        { name: 'Casuals', type: 'line', data: d.casuals, showSymbol: false, lineStyle: { width: 2 }, itemStyle: { color: t.series[0] } },
        { name: 'Subcontractor staff', type: 'line', data: d.staff, showSymbol: false, lineStyle: { width: 2 }, itemStyle: { color: t.series[1] } },
      ],
    };
  }, [daily.data, t]);

  const coreOpt = useMemo(() => {
    const rows = byCore.data;
    if (!rows) return null;
    return {
      ...base(),
      legend: { show: false },
      tooltip: {
        ...base().tooltip, trigger: 'axis', axisPointer: { type: 'shadow' },
        formatter: (ps) => {
          const r = rows[ps[0].dataIndex];
          return `<b>${r.label}</b><br/>${fmt(r.built_km, 1)} of ${fmt(r.planned_km, 1)} km built (${fmt(r.pct, 1)}%)`;
        },
      },
      grid: { ...base().grid, top: 8 },
      xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%', color: t.muted }, splitLine: { lineStyle: { color: t.line } } },
      yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.label), ...axisStyle() },
      series: [
        {
          type: 'bar', stack: 'p', barWidth: 14, data: rows.map((r) => ({ value: r.pct, itemStyle: { color: coreColor(r.id) } })),
        },
        {
          type: 'bar', stack: 'p', barWidth: 14, silent: true, data: rows.map((r) => Math.max(0, 100 - r.pct)), itemStyle: { color: t.track },
          label: { show: true, position: 'insideRight', color: t.text2, formatter: (p) => `${fmt(rows[p.dataIndex].built_km, 0)} / ${fmt(rows[p.dataIndex].planned_km, 0)} km` },
        },
      ],
    };
  }, [byCore.data, t]);

  const pctBars = (rows, color) => rows && {
    ...base(),
    legend: { show: false },
    tooltip: {
      ...base().tooltip, trigger: 'item',
      formatter: (p) => {
        const r = rows[p.dataIndex];
        return `<b>${r.label}</b><br/>${fmt(r.built_km, 1)} of ${fmt(r.planned_km, 1)} km (${fmt(r.pct, 1)}%)<br/>${r.hubs} hubs · click to open`;
      },
    },
    grid: { ...base().grid, top: 8 },
    xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%', color: t.muted }, splitLine: { lineStyle: { color: t.line } } },
    yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.label), ...axisStyle(), axisLabel: { color: t.text2, width: 130, overflow: 'truncate' } },
    series: [{
      type: 'bar', data: rows.map((r) => r.pct), barWidth: 12, itemStyle: { color, borderRadius: [0, 4, 4, 0] },
      showBackground: true, backgroundStyle: { color: t.track, borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: 'right', color: t.text2, formatter: (p) => `${fmt(p.value, 0)}%` },
    }],
  };

  const regionOpt = useMemo(() => pctBars(byRegion.data, t.accent), [byRegion.data, t.accent]); // eslint-disable-line react-hooks/exhaustive-deps
  const subOpt = useMemo(() => pctBars(bySub.data, t.accent), [bySub.data, t.accent]); // eslint-disable-line react-hooks/exhaustive-deps
  const regionEvents = useMemo(() => ({ click: (p) => { const id = byRegion.data?.[p.dataIndex]?.id; if (id) navigate(`/hubs?${regionKind === 'kplc' ? 'kplc_region' : 'admin_region'}=${id}`); } }), [byRegion.data, navigate, regionKind]);
  const costPage = useClientPage(costs.data, 10, JSON.stringify(filters));
  const subEvents = useMemo(() => ({ click: (p) => { const id = bySub.data[p.dataIndex].id; if (id) navigate(`/hubs?subcontractor=${id}`); } }), [bySub.data, navigate]);

  const pipeOpt = useMemo(() => {
    const rows = pipeline.data;
    if (!rows) return null;
    return {
      ...base(),
      legend: { show: false },
      tooltip: { ...base().tooltip, trigger: 'item', formatter: (p) => `<b>${rows[p.dataIndex].label}</b><br/>${p.value} hubs · click to list` },
      grid: { ...base().grid, top: 8 },
      xAxis: { type: 'value', minInterval: 1, ...axisStyle() },
      yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.label), ...axisStyle(), axisLabel: { color: t.text2 } },
      series: [{
        type: 'bar', data: rows.map((r) => r.count), barWidth: 12, itemStyle: { color: t.series[0], borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: 'right', color: t.text2 },
      }],
    };
  }, [pipeline.data, t]);
  const pipeEvents = useMemo(() => ({ click: (p) => navigate(`/hubs?status=${pipeline.data[p.dataIndex].status}`) }), [pipeline.data, navigate]);

  if (summary.error) return <ErrorBox error={summary.error} />;
  if (!S) return <Loading what="dashboard" />;

  const commissioned = (S.status_counts.commissioned || 0) + (S.status_counts.invoiced || 0) + (S.status_counts.paid || 0);
  const showProgramme = hasRole(user, 'pm', 'finance', 'icta');
  const title = { pm: 'Project overview', icta: 'Programme overview', finance: 'Finance overview', inspector: 'Quality overview',
    supervisor: 'My hubs', subcontractor: user.subcontractor_name || 'My hubs' }[user.effective_role];

  return (
    <>
      <PageHead title={title} sub={`${S.hubs} hubs · data as of ${shortDate(S.as_of)} · click any chart to drill down`}>
        <Select value={filters.admin_region} onChange={(v) => setFilters({ ...filters, admin_region: v })} placeholder="All ICTA regions" options={adminRegions} />
        <Select value={filters.kplc_region} onChange={(v) => setFilters({ ...filters, kplc_region: v })} placeholder="All KPLC regions" options={kplcRegions} />
        {!isSub && (
          <Select value={filters.subcontractor} onChange={(v) => setFilters({ ...filters, subcontractor: v })} placeholder="All subcontractors"
            options={(subs.data || []).map((s) => ({ value: s.id, label: s.name }))} />
        )}
      </PageHead>

      <div className="grid kpis">
        {showProgramme && (
          <Kpi label="Programme fibre built" value={fmt(S.built_km, 0)} unit="km" pct={S.built_km / S.programme_km}
            foot={`of ${fmt(S.programme_km)} km target · ${fmt((S.built_km / S.programme_km) * 100, 1)}%`} />
        )}
        {showProgramme && (
          <Kpi label="Institutions connected" value={fmt(S.institutions_connected)} pct={S.institutions_connected / S.programme_institutions}
            foot={`of ${fmt(S.programme_institutions)} target · ${fmt(S.institutions_total)} mapped`} />
        )}
        <Kpi label="Built on these hubs" value={fmt(S.planned_km ? (S.built_km / S.planned_km) * 100 : 0, 1)} unit="%"
          pct={S.planned_km ? S.built_km / S.planned_km : 0} foot={`${fmt(S.built_km, 0)} of ${fmt(S.planned_km, 0)} km planned`} />
        <Kpi label="Built last 7 days" value={fmt(S.km_last_7_days, 1)} unit="km" foot={`${fmt(S.km_last_7_days / 7, 1)} km/day · today ${fmt(S.km_today, 1)} km`} />
        <Kpi label="Hubs commissioned" value={commissioned} unit={`/ ${S.hubs}`} pct={S.hubs ? commissioned / S.hubs : 0}
          foot={`${S.status_counts.built + S.status_counts.pre_commissioned} awaiting inspection`} />
        {hasRole(user, 'pm', 'supervisor') && (
          <Kpi label="Logs awaiting approval" value={S.logs_pending_approval} foot={<Link to="/logs?status=submitted">Review logs →</Link>} />
        )}
        {isSub && <Kpi label="Logs recorded today" value={S.logs_today} foot={S.logs_today ? '' : 'Nothing recorded yet today'} />}
        {S.invoices && (
          <Kpi label="Invoiced to ICTA" value={moneyShort(sumInvoices(S.invoices, ['submitted', 'approved', 'paid']))}
            foot={`${moneyShort(sumInvoices(S.invoices, ['paid']))} paid · ${moneyShort(S.retention_held)} retention`} />
        )}
        {S.costs && (
          <Kpi label="Cost to date (internal)" value={moneyShort(S.costs.total)}
            foot={`${moneyShort(S.costs.materials)} materials · ${moneyShort(S.costs.labour)} labour${S.costs.per_km ? ` · ${moneyShort(S.costs.per_km)}/km` : ''}`} />
        )}
      </div>

      {mapRoles && (
        <>
          <div className="card" style={{ marginTop: 14 }}>
            <div className="row">
              <div><h3>Hubs on the map</h3><div className="hint">Click a hub to see its number of institutions, how many are connected, and its progress</div></div>
              <span className="spacer" />
              <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={showRoutes} onChange={(e) => setShowRoutes(e.target.checked)} /> Route lines</label>
              {hubMap.data && <span className="muted small">{hubMap.data.hubs.length} hubs mapped{hubMap.data.unmapped ? ` · ${hubMap.data.unmapped} without coordinates` : ''}{showRoutes && routeLines.data ? ` · ${routeLines.data.routes.length} route lines` : ''}</span>}
            </div>
            {hubMap.error ? <ErrorBox error={hubMap.error} /> : <HubMap hubs={hubMap.data?.hubs} routes={showRoutes ? routeLines.data?.routes : null} onOpen={(id) => navigate(`/hubs/${id}`)} height={580} />}
          </div>
          <div style={{ marginTop: 14 }}>
            <RegionStats kind={regionKind} setKind={setRegionKind} filters={filters} />
          </div>
        </>
      )}

      <div className="grid cols2" style={{ marginTop: 14 }}>
        <div className="card">
          <div className="row">
            <div><h3>Daily fibre built, by core count</h3><div className="hint">Cable installed or strung · drag the slider to zoom · click a day to see its logs</div></div>
            <span className="spacer" />
            <Select value={days} onChange={setDays} options={[{ value: '30', label: '30 days' }, { value: '60', label: '60 days' }, { value: '90', label: '90 days' }, { value: '180', label: '180 days' }]} />
          </div>
          {dailyOpt ? <Chart option={dailyOpt} onEvents={dailyEvents} height={300} ariaLabel="Daily kilometres built by core count" /> : <Loading />}
        </div>
        <div className="card">
          <h3>Built vs planned, by core count</h3><div className="hint">% of design kilometres installed</div>
          {coreOpt ? <Chart option={coreOpt} height={300} ariaLabel="Built versus planned by core" /> : <Loading />}
        </div>
      </div>

      <div className="grid cols2" style={{ marginTop: 14 }}>
        {!mapRoles && (
          <div className="card">
            <div className="row">
              <div><h3>Progress by region</h3><div className="hint">% of planned km built · click a region for its hubs</div></div>
              <span className="spacer" />
              <div className="seg">
                <button className={regionKind === 'admin' ? 'on' : ''} onClick={() => setRegionKind('admin')}>ICTA</button>
                <button className={regionKind === 'kplc' ? 'on' : ''} onClick={() => setRegionKind('kplc')}>KPLC</button>
              </div>
            </div>
            {regionOpt ? <Chart option={regionOpt} onEvents={regionEvents} height={300} ariaLabel="Progress by region" /> : <Loading />}
          </div>
        )}
        {!isSub && (
          <div className="card">
            <h3>Progress by subcontractor</h3><div className="hint">% of planned km built · click for their hubs</div>
            {subOpt ? <Chart option={subOpt} onEvents={subEvents} height={300} ariaLabel="Progress by subcontractor" /> : <Loading />}
          </div>
        )}
        <div className="card">
          <h3>Hub pipeline</h3><div className="hint">Hubs at each stage · click to list them</div>
          {pipeOpt ? <Chart option={pipeOpt} onEvents={pipeEvents} height={300} ariaLabel="Hub pipeline" /> : <Loading />}
        </div>
        <div className="card">
          <h3>Manpower on site</h3><div className="hint">Daily headcount from build logs</div>
          {manpowerOpt ? <Chart option={manpowerOpt} height={300} ariaLabel="Daily manpower" /> : <Loading />}
        </div>
      </div>

      {canCost && costs.data && (
        <>
          <div className="section-title"><h2>Cost vs invoiced, by hub (internal)</h2><span className="muted small">Highest cost first · material cost uses SAP/CSV unit costs</span></div>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Hub</th><th>Stage</th><th className="r">Built km</th><th className="r">Materials</th><th className="r">Labour</th><th className="r">Total cost</th><th className="r">Cost / km</th><th className="r">Invoiced (excl. VAT)</th><th className="r">Margin</th></tr></thead>
              <tbody>
                {costPage.rows.map((r) => (
                  <tr key={r.hub}>
                    <td><Link to={`/hubs/${r.hub}`}>{r.name}</Link> <span className="muted mono small">{r.code}</span></td>
                    <td><Pill status={r.status}>{r.status_label}</Pill></td>
                    <td className="r num">{fmt(r.built_km, 1)}</td>
                    <td className="r num">{fmt(r.material_cost)}</td>
                    <td className="r num">{fmt(r.labour_cost)}</td>
                    <td className="r num">{fmt(r.total_cost)}</td>
                    <td className="r num">{fmt(r.cost_per_km)}</td>
                    <td className="r num">{r.invoiced ? fmt(r.invoiced) : '—'}</td>
                    <td className="r num" style={r.margin < 0 ? { color: 'var(--crit)' } : undefined}>{r.margin === null ? '—' : fmt(r.margin)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager {...costPage.pager} sizes={[10, 25, 50]} />
        </>
      )}
    </>
  );
}
