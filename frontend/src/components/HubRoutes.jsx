// "Routes" tab on a hub: map of route lines, mapped vs design vs logged km, the line list,
// KML/KMZ/GPX/GeoJSON import with a preview, and KML export.
import { useMemo, useState } from 'react';
import { api, download, useApi } from '../api.js';
import { hasRole, useAuth } from '../auth.jsx';
import RouteMap from './RouteMap.jsx';
import {
  confirmDialog, CORES, coreLabel, dateTime, Empty, fmt, Loading, Modal, notifyError, Pager, Select, toast, useClientPage,
} from './ui.jsx';

const CORE_OPTIONS = CORES.map((c) => ({ value: c, label: coreLabel(c) }));
const MARKER_KINDS = [['closure', 'Joint / splice closure'], ['manhole', 'Manhole'], ['handhole', 'Handhole'], ['pole', 'Pole'], ['odf', 'ODF / cabinet'], ['other', 'Other']];

function RouteImport({ hub, onClose, onDone }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [lines, setLines] = useState([]);
  const [markers, setMarkers] = useState([]);
  const [opts, setOpts] = useState({ kind: 'as_built', replace: false, defaultCore: '', withMarkers: true });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const read = async (f) => {
    setFile(f); setErr(''); setPreview(null);
    if (!f) return;
    setBusy(true);
    const fd = new FormData();
    fd.append('file', f);
    try {
      const p = await api('/routes/preview/', { method: 'POST', body: fd });
      setPreview(p);
      setLines(p.lines.map((l) => ({ ...l, include: true, core: l.core_guess || '' })));
      setMarkers(p.markers.map((m) => ({ ...m, include: true, kind: m.kind_guess })));
      toast(`Read ${p.lines.length} line${p.lines.length === 1 ? '' : 's'} (${fmt(p.total_km, 2)} km) and ${p.markers.length} point${p.markers.length === 1 ? '' : 's'}`, 'info');
    } catch (e) { setErr(e.message); notifyError(e); }
    setBusy(false);
  };

  const chosen = lines.filter((l) => l.include);
  const missingCore = chosen.filter((l) => !l.core && !opts.defaultCore).length;
  const setLine = (i, patch) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const previewRoutes = useMemo(() => chosen.map((l, i) => ({ id: i, name: l.name, core: Number(l.core || opts.defaultCore) || null, kind: opts.kind, length_km: l.length_km, coords: l.coords })), [chosen, opts.defaultCore, opts.kind]);
  const previewMarkers = useMemo(() => (opts.withMarkers ? markers.filter((m) => m.include) : []), [markers, opts.withMarkers]);
  const pg = useClientPage(lines, 15, preview?.file_name);

  const save = async () => {
    setErr('');
    if (opts.replace && !(await confirmDialog({ title: 'Replace existing routes?', message: `All ${opts.kind === 'design' ? 'design' : 'as-built'} routes and points already on ${hub.name} will be deleted and replaced by this file.`, confirmText: 'Replace', danger: true }))) return;
    setBusy(true);
    try {
      const r = await api('/routes/import/', {
        method: 'POST',
        body: {
          hub: hub.id, kind: opts.kind, replace: opts.replace, file_name: preview.file_name, source_format: preview.format,
          lines: chosen.map((l) => ({ name: l.name, description: l.description, core: Number(l.core || opts.defaultCore) || null, coords: l.coords })),
          markers: opts.withMarkers ? markers.filter((m) => m.include).map((m) => ({ name: m.name, kind: m.kind, lat: m.lat, lng: m.lng })) : [],
        },
      });
      toast(`Imported ${r.routes} line${r.routes === 1 ? '' : 's'} (${fmt(r.km, 2)} km) and ${r.markers} point${r.markers === 1 ? '' : 's'}${r.replaced ? ` · replaced ${r.replaced} old line(s)` : ''}`);
      onDone();
    } catch (e) { setErr(e.message); notifyError(e); }
    setBusy(false);
  };

  return (
    <Modal title={`Import routes — ${hub.name}`} onClose={onClose} wide
      actions={<>
        <span className="error" style={{ marginRight: 'auto' }}>{err}</span>
        {preview && <span className="muted small">{chosen.length} line(s) · {fmt(chosen.reduce((s, l) => s + l.length_km, 0), 2)} km{missingCore ? ` · ${missingCore} without core` : ''}</span>}
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className="btn pri" disabled={!preview || busy || (!chosen.length && !previewMarkers.length) || missingCore > 0} onClick={save}>{busy ? 'Working…' : 'Save to hub'}</button>
      </>}>
      <div className="form">
        <label className="full">Route file (KML, KMZ, GPX or GeoJSON in WGS84)
          <input type="file" accept=".kml,.kmz,.gpx,.geojson,.json" onChange={(e) => read(e.target.files[0] || null)} />
        </label>
        <label>This file is<Select value={opts.kind} onChange={(v) => setOpts({ ...opts, kind: v })} options={[{ value: 'as_built', label: 'As-built (what was installed)' }, { value: 'design', label: 'Design (planned route)' }]} /></label>
        <label>Core for lines without one<Select value={opts.defaultCore} onChange={(v) => setOpts({ ...opts, defaultCore: v })} placeholder="— choose per line —" options={CORE_OPTIONS} /></label>
        <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={opts.replace} onChange={(e) => setOpts({ ...opts, replace: e.target.checked })} /> Replace this hub's existing {opts.kind === 'design' ? 'design' : 'as-built'} routes</label>
      </div>
      {!preview && !busy && <p className="muted small">CAD drawings (DWG/DXF) and shapefiles: export them to KML in WGS84 (latitude/longitude) from AutoCAD Map / Civil 3D or QGIS first. Line names like “48C”, “24 core” or “drop” are used to detect the core count.</p>}
      {busy && !preview && <Loading what="file" />}
      {preview && (
        <>
          {preview.warnings.map((w) => <div key={w} className="banner warn" style={{ marginTop: 10 }}>{w}</div>)}
          <div style={{ marginTop: 10 }}><RouteMap routes={previewRoutes} markers={previewMarkers} hub={hub} height={320} /></div>
          {lines.length > 0 && (
            <>
              <div className="tablewrap" style={{ marginTop: 10, maxHeight: 340 }}>
                <table>
                  <thead><tr><th><input type="checkbox" aria-label="Include all" checked={lines.every((l) => l.include)} onChange={(e) => setLines((ls) => ls.map((l) => ({ ...l, include: e.target.checked })))} /></th><th>Line</th><th>Core</th><th className="r">km</th><th className="r">Points</th></tr></thead>
                  <tbody>{pg.rows.map((l) => {
                    const i = lines.indexOf(l);
                    return (
                      <tr key={i}>
                        <td><input type="checkbox" aria-label="Include line" checked={l.include} onChange={(e) => setLine(i, { include: e.target.checked })} /></td>
                        <td><input value={l.name} onChange={(e) => setLine(i, { name: e.target.value })} style={{ width: '100%' }} />{l.outside_kenya && <div className="small" style={{ color: 'var(--crit)' }}>Partly outside Kenya</div>}</td>
                        <td><Select value={l.core} onChange={(v) => setLine(i, { core: v })} placeholder={opts.defaultCore ? `(${coreLabel(opts.defaultCore)})` : 'Choose…'} options={CORE_OPTIONS} /></td>
                        <td className="r num">{fmt(l.length_km, 3)}</td>
                        <td className="r num">{fmt(l.points)}</td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              </div>
              <Pager {...pg.pager} sizes={[15, 50, 100]} />
            </>
          )}
          {markers.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <label className="row small" style={{ gap: 6 }}><input type="checkbox" checked={opts.withMarkers} onChange={(e) => setOpts({ ...opts, withMarkers: e.target.checked })} /> Also import {markers.length} point(s) (closures, manholes, poles…)</label>
              {opts.withMarkers && (
                <div className="row small" style={{ marginTop: 6 }}>
                  {MARKER_KINDS.map(([k, l]) => { const n = markers.filter((m) => m.kind === k).length; return n ? <span key={k} className="pill">{l}: {n}</span> : null; })}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </Modal>
  );
}

export default function HubRoutes({ hub, summary, onChanged }) {
  const { user } = useAuth();
  const canEdit = hasRole(user, 'pm', 'supervisor');
  const map = useApi(`/routes/map/`, { hub: hub.id });
  const list = useApi('/routes/', { hub: hub.id });
  const insts = useApi('/institutions/', { hub: hub.id, page_size: 2000 });
  const [importing, setImporting] = useState(false);
  const [kind, setKind] = useState('');
  const rows = (list.data || []).filter((r) => !kind || r.kind === kind);
  const pg = useClientPage(rows, 15, kind);
  const reload = () => { map.reload(); list.reload(); onChanged?.(); };

  const mapped = useMemo(() => {
    const out = {};
    (list.data || []).forEach((r) => { const k = r.core || 'unknown'; out[k] = out[k] || { design: 0, as_built: 0 }; out[k][r.kind] += Number(r.length_km); });
    return out;
  }, [list.data]);

  const setCore = async (r, core) => {
    try { await api(`/routes/${r.id}/`, { method: 'PATCH', body: { core: core ? Number(core) : null } }); toast('Core updated'); reload(); } catch (e) { notifyError(e); }
  };
  const remove = async (r) => {
    if (!(await confirmDialog({ title: 'Delete route line?', message: `${r.name || 'This line'} (${fmt(r.length_km, 2)} km) will be removed from the map.`, confirmText: 'Delete', danger: true }))) return;
    try { await api(`/routes/${r.id}/`, { method: 'DELETE' }); toast('Route line deleted', 'info'); reload(); } catch (e) { notifyError(e); }
  };

  const planned = Object.fromEntries((hub.plans || []).map((p) => [p.core, Number(p.planned_km)]));
  const coresShown = [...new Set([...Object.keys(planned).map(Number), ...Object.keys(mapped).filter((k) => k !== 'unknown').map(Number)])].sort((a, b) => b - a);

  return (
    <>
      <div className="row" style={{ marginBottom: 10 }}>
        <span className="muted small">Route lines from as-built drawings or design files. Colour = core count; dashed = design.</span>
        <span className="spacer" />
        {(list.data || []).length > 0 && <button className="btn" onClick={() => download('/routes/export/', { hub: hub.id }, `${hub.code}-routes.kml`).then(() => toast('KML downloaded', 'info')).catch(notifyError)}>Export KML</button>}
        {canEdit && <button className="btn pri" onClick={() => setImporting(true)}>Import KML / KMZ / GPX / GeoJSON</button>}
      </div>
      {!map.data ? <Loading what="map" /> : (
        <RouteMap routes={map.data.routes} markers={map.data.markers} institutions={insts.data?.results} hub={hub} />
      )}

      <div className="grid cols2" style={{ marginTop: 14 }}>
        <div className="card">
          <h3>Mapped vs design vs logged</h3>
          <div className="hint">km per core. A big gap between mapped as-built and logged km is worth checking.</div>
          {coresShown.length === 0 ? <Empty>No design quantities or routes yet.</Empty> : (
            <table>
              <thead><tr><th>Core</th><th className="r">Design (plan)</th><th className="r">Design mapped</th><th className="r">As-built mapped</th><th className="r">Logged built</th><th className="r">Gap</th></tr></thead>
              <tbody>{coresShown.map((c) => {
                const ab = mapped[c]?.as_built || 0;
                const logged = Number(summary?.built?.[String(c)] || 0);
                const gap = ab && logged ? (ab - logged) / logged : null;
                return (
                  <tr key={c}>
                    <td>{coreLabel(c)}</td>
                    <td className="r num">{fmt(planned[c], 1)}</td>
                    <td className="r num">{fmt(mapped[c]?.design || 0, 1)}</td>
                    <td className="r num">{fmt(ab, 1)}</td>
                    <td className="r num">{fmt(logged, 1)}</td>
                    <td className="r num" style={gap !== null && Math.abs(gap) > 0.1 ? { color: 'var(--crit)', fontWeight: 600 } : undefined}>{gap === null ? '—' : `${gap > 0 ? '+' : ''}${fmt(gap * 100, 0)}%`}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          )}
          {mapped.unknown && <p className="small" style={{ color: 'var(--crit)' }}>{fmt(mapped.unknown.design + mapped.unknown.as_built, 1)} km of lines have no core count — set it in the list below.</p>}
        </div>
        <div className="card">
          <h3>Points on the routes</h3>
          <div className="hint">Closures, manholes, poles and cabinets imported with the files</div>
          {!map.data ? <Loading /> : (map.data.markers || []).length === 0 ? <Empty>None imported.</Empty> : (
            <table><tbody>{MARKER_KINDS.map(([k, l]) => {
              const n = map.data.markers.filter((m) => m.kind === k).length;
              return n ? <tr key={k}><td>{l}</td><td className="r num">{n}</td></tr> : null;
            })}</tbody></table>
          )}
        </div>
      </div>

      <div className="section-title">
        <h2>Route lines</h2>
        <div className="seg">{[['', 'All'], ['as_built', 'As-built'], ['design', 'Design']].map(([k, l]) => <button key={k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>{l}</button>)}</div>
      </div>
      {!list.data ? <Loading /> : rows.length === 0 ? <Empty>No route lines yet{canEdit ? ' — import a KML/KMZ/GPX/GeoJSON file.' : '.'}</Empty> : (
        <>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Line</th><th>Type</th><th>Core</th><th className="r">km</th><th className="r">Points</th><th>Source</th><th /></tr></thead>
              <tbody>{pg.rows.map((r) => (
                <tr key={r.id}>
                  <td>{r.name || <span className="muted">unnamed</span>}</td>
                  <td>{r.kind_label}</td>
                  <td>{canEdit ? <Select value={r.core ?? ''} onChange={(v) => setCore(r, v)} placeholder="Not set" options={CORE_OPTIONS} style={{ padding: '3px 6px' }} /> : (r.core ? coreLabel(r.core) : '—')}</td>
                  <td className="r num">{fmt(r.length_km, 3)}</td>
                  <td className="r num">{fmt(r.points)}</td>
                  <td className="small">{r.source_file}<div className="muted">{r.imported_by_name} · {dateTime(r.created_at)}</div></td>
                  <td>{canEdit && <button className="btn sm danger" onClick={() => remove(r)}>Delete</button>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <Pager {...pg.pager} sizes={[15, 50, 100]} />
        </>
      )}
      {importing && <RouteImport hub={hub} onClose={() => setImporting(false)} onDone={() => { setImporting(false); reload(); }} />}
    </>
  );
}
