// Thin ECharts wrapper: resizes with its container, re-renders on option change,
// forwards events (e.g. { click: (params) => ... }) for drill-down.
import * as echarts from 'echarts';
import { useEffect, useRef } from 'react';

export default function Chart({ option, height = 280, onEvents, ariaLabel }) {
  const el = useRef(null);
  const chart = useRef(null);

  useEffect(() => {
    chart.current = echarts.init(el.current, null, { renderer: 'canvas' });
    const ro = new ResizeObserver(() => chart.current && chart.current.resize());
    ro.observe(el.current);
    return () => { ro.disconnect(); chart.current.dispose(); chart.current = null; };
  }, []);

  useEffect(() => {
    if (chart.current && option) chart.current.setOption(option, { notMerge: true });
  }, [option]);

  useEffect(() => {
    const c = chart.current;
    if (!c || !onEvents) return undefined;
    Object.entries(onEvents).forEach(([name, fn]) => c.on(name, fn));
    return () => Object.keys(onEvents).forEach((name) => c.off(name));
  }, [onEvents]);

  return <div ref={el} role="img" aria-label={ariaLabel} style={{ width: '100%', height }} />;
}
