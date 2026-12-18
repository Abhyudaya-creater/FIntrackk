import React, {useMemo, useRef, useState} from 'react';
import {ArrowRight, Check, FilePlus2, FolderOpen, RefreshCw, Search, UploadCloud, Zap} from 'lucide-react';
import {Job} from './api';

type Props = {jobs: Job[]; upload: (f: File[], auto: boolean, mode: string) => Promise<void>;
  review: (j: Job) => void; retry: (id: string) => Promise<void>; process: (ids: string[]) => Promise<void>};
const label = (state: string) => ({review: 'Needs review', processing: 'Processing', queued: 'Queued',
  approved: 'Saved', error: 'Import error'}[state] || state);

export function ImportWorkbench({jobs, upload, review, retry, process}: Props) {
  const files = useRef<HTMLInputElement>(null), folder = useRef<HTMLInputElement>(null);
  const [auto, setAuto] = useState(true), [mode, setMode] = useState('fast'), [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState('all'), [query, setQuery] = useState('');
  const [sort, setSort] = useState('recent');
  const [selected, setSelected] = useState(new Set<string>()), [page, setPage] = useState(0);
  const [drag, setDrag] = useState(false);
  const filtered = useMemo(() => jobs.filter(j => (filter === 'all' || (filter === 'attention'
    ? ['review','error'].includes(j.state) : filter === 'processing' ? ['queued','processing'].includes(j.state) : j.state === filter)) &&
    j.filename.toLowerCase().includes(query.toLowerCase())).sort((a, b) =>
      sort === 'name' ? a.filename.localeCompare(b.filename) :
      sort === 'attention' ? Number(['review','error'].includes(b.state)) - Number(['review','error'].includes(a.state)) : 0),
  [jobs, filter, query, sort]);
  const eligible = filtered.filter(j => j.state === 'review').map(j => j.id);
  const chosen = eligible.filter(id => selected.has(id));
  const size = 50, current = Math.min(page, Math.max(0, Math.ceil(filtered.length / size) - 1));
  const send = async (list: File[]) => {
    const pdfs = list.filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (!pdfs.length || busy) return;
    setBusy(true); try { await upload(pdfs, auto, mode); } finally {
      setBusy(false); if (files.current) files.current.value = ''; if (folder.current) folder.current.value = '';
    }
  };
  return <div className="workbench" onDragOver={e => {e.preventDefault(); setDrag(true);}}
    onDragLeave={e => {if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrag(false);}}
    onDrop={e => {e.preventDefault(); setDrag(false); void send([...e.dataTransfer.files]);}}>
    <div className="work-title"><div><div className="work-kicker">DOCUMENT OPERATIONS</div>
      <h1>Import inbox</h1><p>Bring in invoices and resolve exceptions.</p></div>
      <div className="command-group"><button className="secondary" disabled={busy} onClick={() => files.current?.click()}><FilePlus2 size={17}/> Add files</button>
        <button className="primary" disabled={busy} onClick={() => folder.current?.click()}><FolderOpen size={17}/> {busy ? 'Uploading…' : 'Choose folder'}</button></div></div>
    <input hidden ref={files} type="file" multiple accept=".pdf,application/pdf" onChange={e => void send([...e.target.files || []])}/>
    <input hidden ref={el => {folder.current = el; el?.setAttribute('webkitdirectory', '');}} type="file" multiple
      onChange={e => void send([...e.target.files || []])}/>
    <div className={'import-options ' + (drag ? 'drag' : '')}><span className="drop-hint"><UploadCloud size={21}/><span><b>Drop invoice PDFs here</b><small>Files stay on this device</small></span></span>
      <label className="check"><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)}/> Auto post validated invoices</label>
      <label className="ocr-choice"><Zap size={15}/> OCR <select value={mode} onChange={e => setMode(e.target.value)}>
        <option value="fast">Fast</option><option value="enhanced">Enhanced</option></select></label></div>
    <div className="inbox-summary">
      {[['all','All files',jobs.length], ['review','Needs review',jobs.filter(j => j.state === 'review').length],
        ['processing','Processing',jobs.filter(j => ['queued','processing'].includes(j.state)).length],
        ['approved','Saved',jobs.filter(j => j.state === 'approved').length],
        ['error','Errors',jobs.filter(j => j.state === 'error').length]].map(([key, title, count]) =>
        <button key={key} className={filter === key ? 'active' : ''} onClick={() => {setFilter(String(key)); setPage(0); setSelected(new Set());}}>
          <span>{title}</span><b>{count}</b></button>)}
    </div>
    {jobs.some(j => ['queued','processing'].includes(j.state)) && <div className="batch-progress" role="status">
      <span>{jobs.filter(j => ['queued','processing'].includes(j.state)).length} files waiting or processing</span>
      <progress value={jobs.filter(j => !['queued','processing'].includes(j.state)).length} max={jobs.length}/>
      <span>Workspace progress</span></div>}
    <section className="ledger-panel"><div className="ledger-toolbar">
      <label className="search"><Search size={16}/><input placeholder="Search file names" value={query}
        onChange={e => {setQuery(e.target.value); setPage(0); setSelected(new Set());}}/></label>
      <div className="inbox-tools"><span className="muted-text">{filtered.length} files</span>
        <select aria-label="Sort imports" value={sort} onChange={e => {setSort(e.target.value); setPage(0);}}>
          <option value="recent">Recent first</option><option value="name">File name</option><option value="attention">Needs attention first</option>
        </select></div></div>
      {!!eligible.length && <div className="batch-bar"><label className="check"><input type="checkbox"
        checked={chosen.length === eligible.length} onChange={e => setSelected(e.target.checked ? new Set(eligible) : new Set())}/>
        Select all review files</label><span>{chosen.length} selected</span>
        <button className="primary" disabled={!chosen.length || busy} onClick={async () => {
          setBusy(true); try {await process(chosen);} finally {setSelected(new Set()); setBusy(false);}
        }}><Check size={16}/> Process eligible</button></div>}
      <div className="table-wrap"><table className="inbox-table"><thead><tr><th aria-label="Selection"></th><th>Source file</th><th>State</th><th>Result</th><th></th></tr></thead>
        <tbody>{filtered.slice(current * size, (current + 1) * size).map(j => <tr key={j.id}>
          <td>{j.state === 'review' && <input type="checkbox" aria-label={'Select ' + j.filename} checked={selected.has(j.id)}
            onChange={e => {const next = new Set(selected); e.target.checked ? next.add(j.id) : next.delete(j.id); setSelected(next);}}/>}</td>
          <td className="file-name">{j.filename}</td><td><span className={'state-tag ' + j.state}>{label(j.state)}</span></td>
          <td className="muted-text">{j.error || (j.state === 'review' ? j.review_reason || 'Check extracted fields'
            : j.inserted_count || j.skipped_count ? `${j.inserted_count} saved · ${j.skipped_count} duplicates` : '—')}</td>
          <td>{j.state === 'review' ? <button className="text-button" onClick={() => review(j)}>Review <ArrowRight size={15}/></button>
            : j.state === 'error' ? <button className="text-button" onClick={() => void retry(j.id)}><RefreshCw size={15}/> Retry</button> : null}</td>
        </tr>)}</tbody></table></div>
      {!filtered.length && <div className="ledger-empty"><b>{jobs.length ? 'No matching files' : 'No imports yet'}</b>
        <p>{jobs.length ? 'Change the filter or search.' : 'Add PDFs or choose a folder to start processing.'}</p></div>}
      {filtered.length > size && <div className="pagination"><span>Page {current + 1} of {Math.ceil(filtered.length / size)}</span><div>
        <button disabled={!current} onClick={() => setPage(current - 1)}>Previous</button>
        <button disabled={(current + 1) * size >= filtered.length} onClick={() => setPage(current + 1)}>Next</button></div></div>}
    </section>
  </div>;
}
