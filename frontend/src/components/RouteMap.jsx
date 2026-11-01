// Route lines on a Leaflet map: colour = core count, dashed = design, solid = as-built.
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef } from 'react';
import { coreColor } from './chartTheme.js';
import { coreLabel, fmt } from './ui.jsx';

export const CORE_WEIGHT = { 96: 5, 48: 4, 24: 3.5, 12: 3, 2: 2 };
const MARKER_STYLE = {
  closure: { color: '#111', fill: '#ffffff', r: 5 },
  manhole: { color: '#111', fill: '#7a7873', r: 5 },
  handhole: { color: '#111', fill: '#b9b6ad', r: 4 },
  pole: { color: '#5b3a1a', fill: '#a0703c', r: 3.5 },
  odf: { color: '#111', fill: '#0f6b5c', r: 7 },
  other: { color: '#111', fill: '#d0cdc4', r: 4 },
};

/** Add route polylines to a Leaflet layer group. Returns the points (for fitting bounds). */
export function drawRoutes(layer, routes, { onClick } = {}) {
  const pts = [];
  (routes || []).forEach((r) => {
    if (!r.coords?.length) return;
    const latlngs = r.coords.map(([lng, lat]) => [lat, lng]);
    const line = L.polyline(latlngs, {
      color: r.core ? coreColor(r.core) : '#5c6b0f', weight: CORE_WEIGHT[r.core] || 3, opacity: r.kind === 'design' ? 0.75 : 0.95,
      dashArray: r.kind === 'design' ? '6 6' : null, lineCap: 'round',
    });
    const label = `${r.name || 'Route'} — ${r.core ? coreLabel(r.core) : 'core not set'} · ${r.kind === 'design' ? 'design' : 'as-built'} · ${fmt(r.length_km, 2)} km${r.hub_name ? ` · ${r.hub_name}` : ''}`;
    line.bindTooltip(label, { sticky: true });
    if (onClick) line.on('click', () => onClick(r));
    line.addTo(layer);
    pts.push(...latlngs);
  });
  return pts;
}

export function RouteLegend({ routes, markers }) {
  const cores = [...new Set((routes || []).map((r) => r.core).filter(Boolean))].sort((a, b) => b - a);
  const kinds = new Set((routes || []).map((r) => r.kind));
  const mk = [...new Set((markers || []).map((m) => m.kind))];
  if (!cores.length && !mk.length) return null;
  return (
    <div className="legend-row">
      {cores.map((c) => <span key={c}><i style={{ background: coreColor(c), borderRadius: 2, height: 4, width: 18 }} />{coreLabel(c)}</span>)}
      {kinds.has('as_built') && <span><svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="var(--text-2)" strokeWidth="3" /></svg>as-built</span>}
      {kinds.has('design') && <span><svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="var(--text-2)" strokeWidth="3" strokeDasharray="5 4" /></svg>design</span>}
      {mk.map((k) => <span key={k}><i style={{ background: MARKER_STYLE[k]?.fill, border: `1px solid ${MARKER_STYLE[k]?.color}` }} />{k}</span>)}
    </div>
  );
}

/** Detailed map for one hub (or an import preview): routes, markers, institutions and the hub. */
export default function RouteMap({ routes, markers, institutions, hub, height = 480 }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);

  useEffect(() => {
    map.current = L.map(el.current, { scrollWheelZoom: false, preferCanvas: true }).setView([0.2, 37.9], 6);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map.current);
    layer.current = L.layerGroup().addTo(map.current);
    const ro = new ResizeObserver(() => map.current && map.current.invalidateSize());
    ro.observe(el.current);
    return () => { ro.disconnect(); map.current.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    if (!layer.current) return;
    layer.current.clearLayers();
    const pts = drawRoutes(layer.current, routes);
    (institutions || []).forEach((i) => {
      if (i.latitude === null || i.latitude === undefined) return;
      const ll = [Number(i.latitude), Number(i.longitude)];
      L.circleMarker(ll, { radius: 5, color: '#fff', weight: 1.5, fillColor: i.connected ? '#1baf7a' : '#9a988f', fillOpacity: 1 })
        .bindTooltip(`${i.name}${i.connected ? ' — connected' : ''}`).addTo(layer.current);
      pts.push(ll);
    });
    (markers || []).forEach((m) => {
      const st = MARKER_STYLE[m.kind] || MARKER_STYLE.other;
      L.circleMarker([m.lat, m.lng], { radius: st.r, color: st.color, weight: 1.5, fillColor: st.fill, fillOpacity: 1 })
        .bindTooltip(`${m.name || m.kind_label || m.kind}`).addTo(layer.current);
      pts.push([m.lat, m.lng]);
    });
    if (hub?.latitude !== null && hub?.latitude !== undefined) {
      const ll = [Number(hub.latitude), Number(hub.longitude)];
      L.circleMarker(ll, { radius: 9, color: '#fff', weight: 2, fillColor: '#0f6b5c', fillOpacity: 1 }).bindTooltip(`${hub.name} (hub)`).addTo(layer.current);
      pts.push(ll);
    }
    if (pts.length) map.current.fitBounds(pts, { padding: [24, 24], maxZoom: 16 });
  }, [routes, markers, institutions, hub]);

  return (
    <>
      <div ref={el} className="map" style={{ height }} role="region" aria-label="Route map" />
      <RouteLegend routes={routes} markers={markers} />
    </>
  );
}
