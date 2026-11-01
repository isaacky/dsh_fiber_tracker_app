// Photos and signatures attached to a log, inspection, ticket or visit.
import { useRef, useState } from 'react';
import { api, useApi } from '../api.js';
import { dateTime, notifyError, toast } from './ui.jsx';

export function SignatureView({ strokes, width = 220, height = 90 }) {
  const pts = (strokes || []).flat();
  if (!pts.length) return null;
  const xs = pts.map((p) => p[0]); const ys = pts.map((p) => p[1]);
  const minX = Math.min(...xs); const minY = Math.min(...ys);
  const w = Math.max(1, Math.max(...xs) - minX); const h = Math.max(1, Math.max(...ys) - minY);
  return (
    <svg width={width} height={height} viewBox={`${minX - 4} ${minY - 4} ${w + 8} ${h + 8}`} preserveAspectRatio="xMidYMid meet"
      style={{ background: '#fff', border: '1px solid var(--line)', borderRadius: 6 }} role="img" aria-label="Signature">
      {strokes.map((s, i) => (
        <polyline key={i} points={s.map((p) => p.join(',')).join(' ')} fill="none" stroke="#111" strokeWidth={Math.max(1.5, w / 150)} strokeLinecap="round" strokeLinejoin="round" />
      ))}
    </svg>
  );
}

export default function Attachments({ type, id, canUpload = false, title = 'Photos & signatures' }) {
  const list = useApi(id ? '/attachments/' : null, { target_type: type, target_id: id });
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  const rows = list.data || [];
  const photos = rows.filter((a) => a.kind === 'photo');
  const sigs = rows.filter((a) => a.kind === 'signature');

  const upload = async (files) => {
    if (!files?.length) return;
    setBusy(true);
    let ok = 0;
    for (const f of files) {
      const fd = new FormData();
      fd.append('target_type', type); fd.append('target_id', id); fd.append('file', f); fd.append('caption', f.name);
      try { await api('/attachments/', { method: 'POST', body: fd }); ok += 1; } catch (e) { notifyError(e); }
    }
    if (ok) toast(`${ok} photo${ok === 1 ? '' : 's'} added`);
    setBusy(false);
    if (input.current) input.current.value = '';
    list.reload();
  };

  if (!id) return null;
  return (
    <div style={{ marginTop: 14 }}>
      <div className="row" style={{ marginBottom: 8 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>{title} {rows.length > 0 && <span className="muted">({rows.length})</span>}</h3>
        <span className="spacer" />
        {canUpload && <>
          <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" multiple style={{ display: 'none' }} onChange={(e) => upload([...e.target.files])} />
          <button className="btn sm" disabled={busy} onClick={() => input.current?.click()}>{busy ? 'Uploading…' : '+ Add photos'}</button>
        </>}
      </div>
      {list.loading && !list.data ? <div className="muted small">Loading…</div> : rows.length === 0 ? <div className="muted small">None yet. Photos taken in the mobile app appear here after it syncs.</div> : (
        <>
          {photos.length > 0 && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(130px, 1fr))', gap: 8 }}>
              {photos.map((p) => (
                <a key={p.id} href={p.url} target="_blank" rel="noreferrer" title={[p.caption, p.item_text, dateTime(p.taken_at || p.created_at)].filter(Boolean).join(' · ')}
                  style={{ display: 'block', border: '1px solid var(--line)', borderRadius: 8, overflow: 'hidden', textDecoration: 'none', color: 'inherit' }}>
                  <img src={p.url} alt={p.caption || 'Site photo'} loading="lazy" style={{ width: '100%', height: 100, objectFit: 'cover', display: 'block', background: 'var(--surface-2)' }} />
                  <div className="small" style={{ padding: '4px 6px' }}>
                    <div className="muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.item_text || p.caption || p.uploaded_by_name}</div>
                    <div className="muted">{dateTime(p.taken_at || p.created_at)}{p.latitude ? ' · GPS' : ''}</div>
                  </div>
                </a>
              ))}
            </div>
          )}
          {sigs.length > 0 && (
            <div className="row" style={{ marginTop: 10, alignItems: 'flex-start' }}>
              {sigs.map((s) => (
                <div key={s.id}>
                  <SignatureView strokes={s.strokes} />
                  <div className="small"><b>{s.signer_name || '—'}</b> {s.signer_role && <span className="muted">· {s.signer_role}</span>}</div>
                  <div className="muted small">{dateTime(s.taken_at || s.created_at)}</div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
