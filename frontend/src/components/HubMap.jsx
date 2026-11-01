// Map of hubs (Leaflet + OpenStreetMap tiles). Each point is a hub, coloured by stage and
// sized by number of institutions. Clicking a point shows its institution count and progress.
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef } from 'react';
import { drawRoutes, RouteLegend } from './RouteMap.jsx';
import { fmt, HUB_STATUS } from './ui.jsx';

export const STAGE_COLOR = {
  not_started: '#9a988f',
  in_progress: '#2a78d6',
  built: '#eda100',
  pre_commissioned: '#eb6834',
  commissioned: '#1baf7a',
  invoiced: '#0f6b5c',
  paid: '#6250d6',
};

function popupContent(h, onOpen) {
  const el = document.createElement('div');
  el.className = 'hubpop';
  const add = (tag, text, cls) => { const n = document.createElement(tag); n.textContent = text; if (cls) n.className = cls; el.appendChild(n); return n; };
  add('b', h.name);
  add('div', `${h.code} · ${h.county} County`, 'muted small');
  add('div', `${fmt(h.institutions_total)} institutions`, 'big');
  add('div', `${fmt(h.institutions_connected)} connected · ${fmt(h.institutions_total - h.institutions_connected)} to go`, 'small');
  add('div', `Stage: ${h.status_label} · ${fmt(h.progress * 100, 0)}% built (${fmt(h.built_km, 1)} of ${fmt(h.planned_km, 1)} km)`, 'small');
  add('div', `ICTA region: ${h.admin_region || '—'} · KPLC: ${h.kplc_region || '—'}`, 'muted small');
  if (h.subcontractor) add('div', h.subcontractor, 'muted small');
  const btn = add('button', 'Open hub →', 'linkbtn');
  btn.style.marginTop = '6px';
  btn.onclick = () => onOpen(h.id);
  return el;
}

export default function HubMap({ hubs, routes, onOpen, height = 440 }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const routeLayer = useRef(null);
  const openRef = useRef(onOpen);
  openRef.current = onOpen;

  useEffect(() => {
    map.current = L.map(el.current, { scrollWheelZoom: false, zoomSnap: 0.5, preferCanvas: true }).setView([0.2, 37.9], 6);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map.current);
    routeLayer.current = L.layerGroup().addTo(map.current); // under the hub points
    layer.current = L.layerGroup().addTo(map.current);
    const ro = new ResizeObserver(() => map.current && map.current.invalidateSize());
    ro.observe(el.current);
    return () => { ro.disconnect(); map.current.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    if (!layer.current) return;
    layer.current.clearLayers();
    const pts = [];
    (hubs || []).forEach((h) => {
      const m = L.circleMarker([h.lat, h.lng], {
        radius: 6 + Math.min(12, Math.sqrt(h.institutions_total || 0) * 2),
        color: '#ffffff', weight: 1.5, fillColor: STAGE_COLOR[h.status] || '#888', fillOpacity: 0.9,
      });
      m.bindTooltip(`${h.name} — ${h.institutions_total} institutions`, { direction: 'top', offset: [0, -6] });
      m.bindPopup(() => popupContent(h, (id) => openRef.current?.(id)), { minWidth: 220 });
      m.addTo(layer.current);
      pts.push([h.lat, h.lng]);
    });
    if (pts.length) map.current.fitBounds(pts, { padding: [30, 30], maxZoom: 9 });
  }, [hubs]);

  useEffect(() => {
    if (!routeLayer.current) return;
    routeLayer.current.clearLayers();
    drawRoutes(routeLayer.current, routes, { onClick: (r) => openRef.current?.(r.hub) });
  }, [routes]);

  return (
    <>
      <div ref={el} className="map" style={{ height }} role="region" aria-label="Map of hubs" />
      <div className="legend-row">
        {HUB_STATUS.map(([k, l]) => <span key={k}><i style={{ background: STAGE_COLOR[k] }} />{l}</span>)}
        <span className="muted">· bigger circle = more institutions</span>
      </div>
      {routes?.length > 0 && <RouteLegend routes={routes} />}
    </>
  );
}
