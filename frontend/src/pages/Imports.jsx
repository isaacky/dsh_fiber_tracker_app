import { useState } from 'react';
import { api, download, useApi, usePaged } from '../api.js';
import { Empty, ErrorBox, Loading, notifyError, PageHead, Pager, Select, toast, useClientPage } from '../components/ui.jsx';

export default function Imports() {
  const kinds = useApi('/imports/kinds/');
  const history = usePaged('/imports/', {}, 25);
  const [kind, setKind] = useState('materials');
  const [file, setFile] = useState(null);
  const [dryRun, setDryRun] = useState(true);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const k = kinds.data?.kinds.find((x) => x.code === kind);
  const errPage = useClientPage(result?.errors, 20, result?.id);

  const upload = async () => {
    if (!file) { setErr('Choose a CSV file first.'); return; }
    setBusy(true); setErr(''); setResult(null);
    const fd = new FormData();
    fd.append('kind', kind); fd.append('file', file); fd.append('dry_run', dryRun ? 'true' : 'false');
    try {
      const r = await api('/imports/upload/', { method: 'POST', body: fd });
      setResult(r); history.reload();
      if (r.rows_failed) toast(`${r.rows_failed} row${r.rows_failed === 1 ? '' : 's'} with problems — see the list`, 'warn', 7000);
      else toast(dryRun ? `Check passed: ${r.rows_total} rows OK — nothing saved yet` : `Imported ${r.rows_created} new, ${r.rows_updated} updated`);
    } catch (e) { setErr(e.message); notifyError(e); }
    setBusy(false);
  };

  return (
    <>
      <PageHead title="Data imports" sub="Load SAP exports and master data from CSV. The same rules will apply when the live SAP connection is switched on." />
      {kinds.data && (
        <div className={`banner ${kinds.data.sap_configured ? '' : 'warn'}`}>
          {kinds.data.sap_configured
            ? 'SAP connection is configured — scheduled syncs run with `manage.py sync_sap`. CSV uploads still work for corrections.'
            : 'SAP connection not configured yet. Export material master and goods issues from SAP as CSV and upload them here.'}
        </div>
      )}
      <ErrorBox error={kinds.error} />
      <div className="grid cols2">
        <div className="card">
          <h3>Upload a CSV</h3>
          <div className="hint">Run a check first: it validates every row and reports problems without saving.</div>
          <div className="form" style={{ gridTemplateColumns: '1fr' }}>
            <label>What are you importing?
              <Select value={kind} onChange={(v) => { setKind(v); setResult(null); }} options={(kinds.data?.kinds || []).map((x) => ({ value: x.code, label: x.label }))} />
            </label>
            {k && (
              <div className="small">
                <div className="muted">Columns:</div>
                <div className="mono" style={{ wordBreak: 'break-word' }}>{k.columns.join(', ')}</div>
                <div className="muted" style={{ marginTop: 4 }}>{k.help}</div>
                <button className="btn sm" style={{ marginTop: 8 }} onClick={() => download('/imports/template/', { kind }, `${kind}-template.csv`).catch(notifyError)}>Download template</button>
              </div>
            )}
            <label>CSV file<input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} /></label>
            <label style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} /> Check only (don't save)
            </label>
            {err && <div className="error">{err}</div>}
            <button className="btn pri" disabled={busy} onClick={upload}>{busy ? 'Working…' : dryRun ? 'Check file' : 'Import file'}</button>
          </div>
        </div>
        <div className="card">
          <h3>Result</h3>
          {!result ? <div className="hint">Upload a file to see the result here.</div> : (
            <>
              <p>
                <b>{result.rows_total}</b> rows · <b>{result.rows_created}</b> new · <b>{result.rows_updated}</b> updated ·{' '}
                <b style={{ color: result.rows_failed ? 'var(--crit)' : undefined }}>{result.rows_failed}</b> with errors
                {result.dry_run && <span className="muted"> — check only, nothing saved</span>}
              </p>
              {result.rows_failed > 0 && (<>
                <div className="tablewrap" style={{ maxHeight: 300 }}>
                  <table><thead><tr><th>Row</th><th>Problem</th></tr></thead>
                    <tbody>{errPage.rows.map((e) => <tr key={e.row}><td className="num">{e.row}</td><td>{e.error}</td></tr>)}</tbody></table>
                </div>
                <Pager {...errPage.pager} />
              </>)}
              {result.dry_run && result.rows_failed === 0 && <button className="btn pri" onClick={() => { setDryRun(false); }}>Looks good — untick "Check only" and import</button>}
            </>
          )}
        </div>
      </div>
      <div className="section-title"><h2>Import history</h2></div>
      {!history.data ? <Loading /> : history.rows.length === 0 ? <Empty>No imports yet.</Empty> : (<>
        <div className="tablewrap">
          <table>
            <thead><tr><th>When</th><th>Type</th><th>File</th><th>By</th><th className="r">Rows</th><th className="r">New</th><th className="r">Updated</th><th className="r">Errors</th><th>Mode</th></tr></thead>
            <tbody>{history.rows.map((b) => (
              <tr key={b.id}>
                <td className="small num">{b.created_at.slice(0, 16).replace('T', ' ')}</td><td>{b.kind_label}</td><td className="small">{b.file_name}</td>
                <td className="small">{b.uploaded_by_name}</td><td className="r num">{b.rows_total}</td><td className="r num">{b.rows_created}</td>
                <td className="r num">{b.rows_updated}</td><td className="r num">{b.rows_failed}</td><td className="small">{b.dry_run ? 'Check only' : b.source.toUpperCase()}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <Pager {...history.pager} />
      </>)}
    </>
  );
}
