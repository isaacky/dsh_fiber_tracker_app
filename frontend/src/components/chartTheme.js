// Shared chart styling. Colours come from the CSS variables in styles.css so light/dark
// stay in sync; the core-count palette is a CVD-checked categorical order.
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function theme() {
  return {
    text: css('--text'), text2: css('--text-2'), muted: css('--muted'), line: css('--line'),
    surface: css('--surface'), accent: css('--accent'), track: css('--track'),
    series: [css('--s1'), css('--s2'), css('--s3'), css('--s4'), css('--s5')],
    crit: css('--crit'),
  };
}

export const CORE_ORDER = [96, 48, 24, 12, 2];
export function coreColor(core) {
  return theme().series[CORE_ORDER.indexOf(Number(core))] || theme().accent;
}

export function base() {
  const t = theme();
  return {
    textStyle: { fontFamily: 'IBM Plex Sans, system-ui, sans-serif', color: t.text2 },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    tooltip: {
      backgroundColor: t.text, borderWidth: 0, textStyle: { color: t.surface, fontSize: 12.5 },
      extraCssText: 'border-radius:8px;box-shadow:0 4px 18px rgba(0,0,0,.2);',
    },
    legend: { top: 0, left: 0, icon: 'roundRect', itemWidth: 10, itemHeight: 10, textStyle: { color: t.text2 } },
  };
}

export function axisStyle() {
  const t = theme();
  return {
    axisLine: { lineStyle: { color: t.line } },
    axisTick: { show: false },
    axisLabel: { color: t.muted, fontSize: 11 },
    splitLine: { lineStyle: { color: t.line } },
  };
}
