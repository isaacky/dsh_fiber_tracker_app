import { useMemo, useState } from 'react';
import { useApi } from '../api.js';
import { useAuth } from '../auth.jsx';
import Chart from '../components/Chart.jsx';
import { axisStyle, base, theme } from '../components/chartTheme.js';
import { ErrorBox, fmt, Kpi, Loading, moneyShort, PageHead, Pager, Select, shortDate, useClientPage } from '../components/ui.jsx';

export default function Manpower() {
  const { user } = useAuth();
  const [days, setDays] = useState('60');
  const rows = useApi('/dashboard/manpower/');
  const daily = useApi('/dashboard/daily/', { days });
  const cost = user.can_see_costs;
  const t = useMemo(() => theme(), []);

  const option = useMemo(() => {
    const d = daily.data;
    if (!d) return null;
    return {
      ...base(),
      tooltip: { ...base().tooltip, trigger: 'axis' },
      legend: { ...base().legend, data: ['Skilled casuals', 'Unskilled casuals', 'Subcontractor staff'] },
      grid: { ...base().grid, bottom: 36 },
      xAxis: { type: 'category', data: d.dates.map(shortDate), ...axisStyle(), splitLine: { show: false } },
      yAxis: { type: 'value', name: 'people', ...axisStyle() },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 4, borderColor: t.line }],
      series: [
        { name: 'Skilled casuals', type: 'bar', stack: 'p', data: d.casuals_skilled, itemStyle: { color: t.series[0], borderColor: t.surface, borderWidth: 1 }, barMaxWidth: 22 },
        { name: 'Unskilled casuals', type: 'bar', stack: 'p', data: d.casuals_unskilled, itemStyle: { color: t.series[2], borderColor: t.surface, borderWidth: 1 }, barMaxWidth: 22 },
        { name: 'Subcontractor staff', type: 'bar', stack: 'p', data: d.staff, itemStyle: { color: t.series[1], borderColor: t.surface, borderWidth: 1 }, barMaxWidth: 22 },
      ],
    };
  }, [daily.data, t]);

  const r = rows.data || [];
  const pg = useClientPage(r, 25);
  const tot = (k) => r.reduce((s, x) => s + (x[k] || 0), 0);
  return (
    <>
      <PageHead title="Manpower" sub="Skilled and unskilled casual labourers and subcontractor staff, from daily build logs" />
      <ErrorBox error={rows.error} />
      <div className="grid kpis">
        <Kpi label="Skilled casual man-days" value={fmt(tot('skilled_casual_days'))} />
        <Kpi label="Unskilled casual man-days" value={fmt(tot('unskilled_casual_days'))} />
        <Kpi label="Staff man-days" value={fmt(tot('staff_days'))} />
        <Kpi label="Man-days per km built" value={tot('km_built') ? fmt((tot('casual_days') + tot('staff_days')) / tot('km_built'), 1) : '—'} />
        {cost && <Kpi label="Labour cost to date" value={moneyShort(tot('labour_cost'))} foot="Uses each subcontractor's daily rates" />}
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <div className="row">
          <div><h3>Daily headcount</h3><div className="hint">People on site per day · drag to zoom · click legend to hide a series</div></div>
          <span className="spacer" />
          <Select value={days} onChange={setDays} options={[{ value: '30', label: '30 days' }, { value: '60', label: '60 days' }, { value: '90', label: '90 days' }]} />
        </div>
        {option ? <Chart option={option} height={280} ariaLabel="Daily headcount" /> : <Loading />}
      </div>
      <div className="section-title"><h2>By subcontractor</h2></div>
      {!rows.data ? <Loading /> : (
        <div className="tablewrap">
          <table>
            <thead><tr><th>Subcontractor</th><th>Contact</th><th className="r">Working days</th><th className="r">Skilled casual man-days</th><th className="r">Unskilled casual man-days</th><th className="r">Staff man-days</th><th className="r">km built</th><th className="r">Man-days / km</th>{cost && <th className="r">Labour cost</th>}</tr></thead>
            <tbody>{pg.rows.map((x) => (
              <tr key={x.subcontractor}>
                <td>{x.name}</td><td className="small">{x.contact}<div className="muted mono">{x.phone}</div></td>
                <td className="r num">{x.working_days}</td><td className="r num">{fmt(x.skilled_casual_days)}</td><td className="r num">{fmt(x.unskilled_casual_days)}</td><td className="r num">{fmt(x.staff_days)}</td>
                <td className="r num">{fmt(x.km_built, 1)}</td><td className="r num">{fmt(x.man_days_per_km, 1)}</td>
                {cost && <td className="r num">{fmt(x.labour_cost)}</td>}
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <Pager {...pg.pager} />
    </>
  );
}
