import React, {useCallback, useEffect, useState} from 'react';
import {ArrowLeft, ArrowRight, Check, CircleAlert, FileText, Minus, Plus, X} from 'lucide-react';
import {Invoice, Job, json, money, request} from './api';

type Props = {job: Job; close: () => void; saved: () => Promise<void>};
const textFields = [
  ['number','Invoice ID'], ['transaction_id','Transaction reference'], ['account','Client'],
  ['account_id','Account ID'], ['gstin','Customer GSTIN'], ['date','Document date']
] as const;
const amounts = [['subtotal','Subtotal'], ['tax','Tax'], ['total','Total']] as const;

export function ReviewWorkbench({job, close, saved}: Props) {
  const [records, setRecords] = useState<Invoice[]>(job.records.map(r => ({...r})));
  const [selected, setSelected] = useState(new Set<number>(job.records.length === 1 ? [0] : []));
  const [index, setIndex] = useState(0), [page, setPage] = useState(job.records[0]?.source_pages?.[0] || 1);
  const [field, setField] = useState('number'), [image, setImage] = useState(''), [imageError, setImageError] = useState('');
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [dirty, setDirty] = useState(false);
  const [note, setNote] = useState(''), [actor, setActor] = useState(() => localStorage.getItem('fintrack-operator') || '');
  const [matchIndex, setMatchIndex] = useState(0);
  const [zoom, setZoom] = useState(100), [existing, setExisting] = useState<Invoice | null>(null);
  const [matchError, setMatchError] = useState('');
  const row = records[index];
  const conflict = !!row?.warnings?.some(w => w.includes('already exists with different financial data'));
  const matchNumber = row?.number, matchTransaction = row?.transaction_id, matchKind = row?.kind, matchDate = row?.date;
  useEffect(() => {
    let alive = true; setExisting(null); setMatchError('');
    if (conflict) void json<Invoice | null>('/documents/match', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({number: matchNumber, transaction_id: matchTransaction, kind: matchKind, date: matchDate})})
      .then(r => {if (alive) setExisting(r);}).catch(() => {if (alive) setMatchError('Could not load the saved record.');});
    return () => {alive = false;};
  }, [conflict, matchNumber, matchTransaction, matchKind, matchDate]);
  const move = useCallback((next: number) => {
    if (next < 0 || next >= records.length) return;
    setIndex(next); setPage(records[next].source_pages?.[0] || 1); setField('number');
  }, [records]);
  const exit = useCallback(() => {
    if (!dirty || window.confirm('Discard unsaved changes to this review?')) close();
  }, [dirty, close]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {e.preventDefault(); exit();}
      if (e.altKey && e.key === 'ArrowRight') {e.preventDefault(); move(index + 1);}
      if (e.altKey && e.key === 'ArrowLeft') {e.preventDefault(); move(index - 1);}
    };
    window.addEventListener('keydown', key); return () => window.removeEventListener('keydown', key);
  }, [exit, index, move]);
  useEffect(() => {
    let alive = true, url = ''; setImage(''); setImageError('');
    void request('/source/' + job.source + '/page/' + page).then(r => r.blob()).then(blob => {
      if (alive) {url = URL.createObjectURL(blob); setImage(url);}
    }).catch(() => {if (alive) setImageError('Unable to render this page.');});
    return () => {alive = false; if (url) URL.revokeObjectURL(url);};
  }, [job.source, page]);
  if (!row) return null;
  const locationKey = field === 'date' ? 'date_text' : field === 'total' ? 'printed_total'
    : field === 'tax' && row.igst != null ? 'igst' : field;
  const locations = row.locations?.[locationKey] || [];
  const highlight = locations[matchIndex] || locations.find(l => l.page === page);
  const focus = (key: string) => {
    setField(key); setMatchIndex(0);
    const locKey = key === 'date' ? 'date_text' : key === 'total' ? 'printed_total'
      : key === 'tax' && row.igst != null ? 'igst' : key;
    const loc = row.locations?.[locKey]?.[0]; if (loc) setPage(loc.page);
  };
  const update = (key: string, value: string | number | null) => {
    if ((row as unknown as Record<string, unknown>)[key] === value) return;
    setDirty(true); setRecords(old => old.map((r, i) => i === index ? {...r, [key]: value} : r));
  };
  const delta = row.subtotal !== null && row.tax !== null && row.total !== null ? row.subtotal + row.tax - row.total : null;
  const save = async () => {
    if (!actor.trim() || !note.trim()) {setError('Enter an operator name and review reason.'); return;}
    localStorage.setItem('fintrack-operator', actor.trim());
    setBusy(true); setError('');
    try {
      const result = await json<{conflicts: number; remaining: number}>('/jobs/' + job.id + '/approve', {
        method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({
          records: records.map((r, i) => selected.has(i) ? {...r, review_note: note, review_actor: actor} : r), selected: [...selected]})
      });
      if (result.conflicts || result.remaining) {
        const next = await json<Job>('/jobs/' + job.id);
        setRecords(next.records); setSelected(new Set()); setIndex(0); setPage(next.records[0]?.source_pages?.[0] || 1);
        setDirty(false); setError(result.conflicts ? 'Conflicting IDs remain in review. Check the existing register before correcting them.' : 'Selected records saved. Remaining records are still in review.');
      } else await saved();
    } catch (e) {setError(String(e));} finally {setBusy(false);}
  };
  return <div className="review-screen" role="dialog" aria-modal="true" aria-label="Invoice review workspace">
    <header className="review-header"><button className="icon-button" aria-label="Back to inbox" onClick={exit}><ArrowLeft size={19}/></button>
      <div className="review-heading"><div className="work-kicker">REVIEW WORKSPACE</div><h2>{job.filename}</h2></div>
      <div className="review-nav"><button className="secondary" disabled={!index} onClick={() => move(index - 1)}><ArrowLeft size={16}/> Previous</button>
        <span>{index + 1} / {records.length}</span><button className="secondary" disabled={index + 1 >= records.length} onClick={() => move(index + 1)}>Next <ArrowRight size={16}/></button></div>
      <button className="icon-button" aria-label="Close review" onClick={exit}><X size={19}/></button></header>
    <div className="review-workspace">
      <section className="source-pane"><div className="pane-bar"><b><FileText size={16}/> Source document</b>
        <div className="review-nav"><button className="icon-button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={15}/></button>
          <span>Page {page} / {row.page_count || 1}</span><button className="icon-button" aria-label="Next page" disabled={page >= (row.page_count || 1)} onClick={() => setPage(page + 1)}><ArrowRight size={15}/></button></div></div>
        {locations.length > 1 && <div className="match-bar">Multiple matches
          <button className="text-button" onClick={() => {const next = (matchIndex + 1) % locations.length;
            setMatchIndex(next); setPage(locations[next].page);}}>Show next match</button></div>}
        <div className="zoom-bar"><span>Preview zoom</span><div>
          <button className="icon-button" aria-label="Zoom out" disabled={zoom <= 75} onClick={() => setZoom(z => z - 25)}><Minus size={15}/></button>
          <button className="zoom-value" title="Reset to fit width" onClick={() => setZoom(100)}>{zoom}%</button>
          <button className="icon-button" aria-label="Zoom in" disabled={zoom >= 200} onClick={() => setZoom(z => z + 25)}><Plus size={15}/></button>
        </div></div>
        <div className="source-scroll">{imageError ? <p>{imageError}</p> : image ? <div className="source-image" style={{width: zoom + '%', maxWidth: 850 * zoom / 100}}>
          <img src={image} alt={'Source PDF page ' + page}/>{highlight && <span className="source-highlight" style={{
            left: highlight.x * 100 + '%', top: highlight.y * 100 + '%', width: highlight.w * 100 + '%', height: highlight.h * 100 + '%'
          }}/>}</div> : <p>Rendering page…</p>}</div></section>
      <section className="fields-pane"><div className="pane-bar"><b>Extracted fields</b><span className="muted-text">{row.kind === 'credit_memo' ? 'Credit memo' : 'Tax invoice'}</span></div>
        <div className="fields-scroll">
          {!!(row.review_reasons?.length || row.warnings?.length) && <div className="review-warnings">
            {[...new Set([...(row.review_reasons || []), ...(row.warnings || [])])].map(w => <div key={w}><CircleAlert size={15}/> {w}</div>)}</div>}
          {conflict && <div className="conflict-compare"><b>Compare with saved record</b>
            {existing ? <table><thead><tr><th>Field</th><th>Saved</th><th>Incoming</th></tr></thead><tbody>
              {(['account_id','gstin','date','subtotal','tax','total'] as const).map(key => {
                const format = (r: Invoice) => ['subtotal','tax','total'].includes(key) ? money(r[key] as number | null) : String(r[key] || '—');
                const a = format(existing), b = format(row);
                return <tr key={key} className={a !== b ? 'different' : ''}><td>{key}</td><td>{a}</td><td>{b}</td></tr>;
              })}</tbody></table> : <p>{matchError || 'Loading saved record…'}</p>}
            <p>Correct the incoming identity or amounts before saving.</p></div>}
          <div className="field-section-title">Identity</div>
          <div className="field-grid">{textFields.map(([key, label]) => <label className="field" key={key}>{label}
            <input value={row[key] || ''} onFocus={() => focus(key)} onChange={e => update(key, e.target.value)}/></label>)}</div>
          <div className="field-section-title">Amounts · INR</div>
          <div className="field-grid">{amounts.map(([key, label]) => <label className="field" key={key}>{label}
            <input key={index + ':' + key} type="number" min="0" step="0.01" defaultValue={row[key] === null ? '' : (row[key] || 0) / 100}
              onFocus={() => focus(key)} onBlur={e => {const n = e.target.value === '' ? null : Math.round(Number(e.target.value) * 100);
                if (n === null || (Number.isSafeInteger(n) && n >= 0)) update(key, n);}}/></label>)}</div>
          <details className="line-items"><summary>Tax components</summary><div className="field-grid">
            {(['igst','cgst','sgst'] as const).map(key => <label className="field" key={key}>{key.toUpperCase()}
              <input key={index + ':' + key} type="number" min="0" step="0.01" defaultValue={row[key] == null ? '' : row[key]! / 100}
                onFocus={() => focus(key)} onBlur={e => {const n = e.target.value === '' ? null : Math.round(Number(e.target.value) * 100);
                  if (n === null || (Number.isSafeInteger(n) && n >= 0)) update(key, n); }}/></label>)}</div></details>
          <div className={'reconcile-strip ' + (delta === 0 ? 'balanced' : 'unbalanced')}>
            {delta === null ? 'Missing amounts' : delta === 0 ? 'Subtotal + tax matches total' : 'Difference: ' + money(delta)}</div>
          {!row.locations && <p className="muted-text">Source highlighting is unavailable for this record.</p>}
          {!!row.lines?.length && <details className="line-items"><summary>Campaign lines ({row.lines.length})</summary>
            {row.lines.map((line, i) => <div className="line-item" key={i}><b>{line.campaign}</b><span>{line.ad_set}</span>
              <label className="field">Amount (INR)<input type="number" min="0" step="0.01" key={index + ':' + i}
                defaultValue={line.amount == null ? '' : line.amount / 100} onBlur={e => {
                  const n = e.target.value === '' ? null : Math.round(Number(e.target.value) * 100);
                  if (n !== null && (!Number.isSafeInteger(n) || n < 0)) return;
                  setDirty(true); setRecords(old => old.map((r, nrow) => nrow === index ? {...r,
                    lines: r.lines?.map((l, nline) => nline === i ? {...l, amount: n} : l)} : r));
                }}/></label></div>)}</details>}
          <label className="field">Operator name<input value={actor} onChange={e => {setActor(e.target.value); setDirty(true);}}/></label>
          <label className="field">Review reason<input value={note} onChange={e => {setNote(e.target.value); setDirty(true);}}
            placeholder="Reason for correction or approval"/></label>
          {error && <div className="review-warnings" role="alert">{error}</div>}
        </div>
        <footer className="review-footer"><label className="check"><input type="checkbox" checked={selected.size === records.length}
          onChange={e => setSelected(e.target.checked ? new Set(records.map((_, i) => i)) : new Set())}/> Select all</label>
          <label className="check"><input type="checkbox" checked={selected.has(index)} onChange={e => {
            const next = new Set(selected); e.target.checked ? next.add(index) : next.delete(index); setSelected(next);
          }}/> This record</label>
          <button className="primary" disabled={busy || !selected.size} onClick={() => void save()}><Check size={16}/> Save {selected.size} selected</button></footer>
      </section>
    </div>
  </div>;
}
