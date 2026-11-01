// Statistics per region for the ICTA and PM dashboards, switchable between
// ICTA administrative regions and KPLC regions.
import { useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApi } from '../api.js';
import Chart from './Chart.jsx';
import { axisStyle, base, theme } from './chartTheme.js';
import { ErrorBox, fmt, Loading, moneyShort, Pager, useClientPage } from './ui.jsx';

export default function RegionStats({ kind, setKind, filters }) {
  const navigate = useNavigate();
  const stats = useApi('/dashboard/regions/', { ...filters, kind });
  const rows = stats.data || [];
  const pg = useClientPage(rows, 10, kind);
  const t = useMemo(() => theme(), []);
  const showMoney = rows.some((r) => r.invoiced !== undefined);
  const param = kind === 'kplc' ? 'kplc_region' : 'admin_region';

  const sorted = useMemo(() => [...rows].sort((a, b) => b.target_km - a.target_km), [rows]);
  const option = useMemo(() => {
    if (!sorted.length) return null;
    const r = sorted;
    return {
      ...base(),
      legend: { ...base().legend, data: ['Built km', 'Remaining to target'] },
      tooltip: {
        ...base().tooltip, trigger: 'axis', axisPointer: { type: 'shadow' },
        formatter: (ps) => {
          const x = r[ps[0].dataIndex];
          return `<b>${x.name}</b><br/>${fmt(x.built_km, 1)} of ${fmt(x.target_km, 1)} km (${fmt(x.pct_of_target, 1)}%)${x.target_km_set ? '' : '<br/><i>target = sum of hubs</i>'}<br/>${x.hubs} hubs · ${x.institutions_connected}/${x.target_institutions} institutions<br/>Click to list hubs`;
        },
      },
      grid: { ...base().grid, top: 30 },
      xAxis: { type: 'value', name: 'km', ...axisStyle() },
      yAxis: { type: 'category', inverse: true, data: r.map((x) => x.name), ...axisStyle(), axisLabel: { color: t.text2, width: 130, overflow: 'truncate' } },
      series: [
        { name: 'Built km', type: 'bar', stack: 'k', data: r.map((x) => x.built_km), barWidth: 14, itemStyle: { color: t.accent } },
        {
          name: 'Remaining to target', type: 'bar', stack: 'k', data: r.map((x) => Math.max(0, x.target_km - x.built_km)), barWidth: 14,
          itemStyle: { color: t.track, borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: 'right', color: t.text2, formatter: (p) => `${fmt(r[p.dataIndex].pct_of_target, 0)}%` },
        },
      ],
    };
  }, [sorted, t]);
  const events = useMemo(() => ({
    click: (p) => { const x = sorted[p.dataIndex]; if (x?.id) navigate(`/hubs?${param}=${x.id}`); },
  }), [sorted, navigate, param]);

  const total = rows.reduce((a, r) => ({
    hubs: a.hubs + r.hubs, target_km: a.target_km + r.target_km, built_km: a.built_km + r.built_km,
    week: a.week + r.km_last_7_days, inst: a.inst + r.institutions_connected, instT: a.instT + r.target_institutions,
    com: a.com + r.hubs_commissioned, wait: a.wait + r.hubs_awaiting_inspection, inv: a.inv + (r.invoiced || 0), paid: a.paid + (r.paid || 0),
  }), { hubs: 0, target_km: 0, built_km: 0, week: 0, inst: 0, instT: 0, com: 0, wait: 0, inv: 0, paid: 0 });

  return (
    <div className="card">
      <div className="row">
        <div><h3>Statistics per region</h3><div className="hint">Built km against each region's target (blank targets use the sum of its hubs) · click a bar or row for its hubs</div></div>
        <span className="spacer" />
        <div className="seg">
          <button className={kind === 'admin' ? 'on' : ''} onClick={() => setKind('admin')}>ICTA regions</button>
          <button className={kind === 'kplc' ? 'on' : ''} onClick={() => setKind('kplc')}>KPLC regions</button>
        </div>
      </div>
      {stats.error ? <ErrorBox error={stats.error} /> : !stats.data ? <Loading /> : (
        <>
          {option && <Chart option={option} onEvents={events} height={Math.max(220, rows.length * 34 + 60)} ariaLabel="Built km against target per region" />}
          <div className="tablewrap" style={{ marginTop: 10 }}>
            <table>
              <thead><tr>
                <th>Region</th><th className="r">Hubs</th><th className="r">Target km</th><th className="r">Built km</th><th className="r">% of target</th>
                <th className="r">Last 7 days</th><th className="r">Institutions connected</th><th className="r">Commissioned</th><th className="r">Awaiting inspection</th>
                {showMoney && <><th className="r">Invoiced</th><th className="r">Paid</th></>}
              </tr></thead>
              <tbody>
                {pg.rows.map((r) => (
                  <tr key={r.id ?? 'none'} style={{ cursor: r.id ? 'pointer' : undefined }} onClick={() => r.id && navigate(`/hubs?${param}=${r.id}`)}>
                    <td>{r.name}</td>
                    <td className="r num">{r.hubs}</td>
                    <td className="r num" title={r.target_km_set ? 'Target set in Settings' : 'Sum of hub design km'}>{fmt(r.target_km, 1)}{!r.target_km_set && <span className="muted">*</span>}</td>
                    <td className="r num">{fmt(r.built_km, 1)}</td>
                    <td className="r num">{fmt(r.pct_of_target, 1)}%</td>
                    <td className="r num">{fmt(r.km_last_7_days, 1)}</td>
                    <td className="r num">{fmt(r.institutions_connected)} / {fmt(r.target_institutions)}</td>
                    <td className="r num">{r.hubs_commissioned}</td>
                    <td className="r num">{r.hubs_awaiting_inspection}</td>
                    {showMoney && <><td className="r num">{moneyShort(r.invoiced)}</td><td className="r num">{moneyShort(r.paid)}</td></>}
                  </tr>
                ))}
                <tr>
                  <td><b>All regions</b></td><td className="r num"><b>{total.hubs}</b></td><td className="r num"><b>{fmt(total.target_km, 1)}</b></td>
                  <td className="r num"><b>{fmt(total.built_km, 1)}</b></td><td className="r num"><b>{fmt(total.target_km ? (total.built_km / total.target_km) * 100 : 0, 1)}%</b></td>
                  <td className="r num"><b>{fmt(total.week, 1)}</b></td><td className="r num"><b>{fmt(total.inst)} / {fmt(total.instT)}</b></td>
                  <td className="r num"><b>{total.com}</b></td><td className="r num"><b>{total.wait}</b></td>
                  {showMoney && <><td className="r num"><b>{moneyShort(total.inv)}</b></td><td className="r num"><b>{moneyShort(total.paid)}</b></td></>}
                </tr>
              </tbody>
            </table>
          </div>
          <Pager {...pg.pager} sizes={[10, 25, 50]} />
          <div className="muted small" style={{ marginTop: 6 }}>* no target set for this region in Settings — using the sum of its hubs' design km.</div>
        </>
      )}
    </div>
  );
}
