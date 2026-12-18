import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, ArrowDownToLine, ArrowLeft, ArrowRight, BarChart3, Check, CheckCircle2,
  ChevronDown, CircleAlert, Clock3, CloudOff, FileCheck2, FilePlus2, FileSpreadsheet,
  FileText, FolderOpen, LayoutDashboard, ListFilter, LoaderCircle, LockKeyhole, Plus,
  RefreshCw, Search, Settings2, ShieldCheck, UploadCloud, UsersRound, Wallet, X, Scale
} from 'lucide-react';
import { dateLabel, download, Invoice, Job, json, money, request } from './api';
import { ImportWorkbench } from './ImportWorkbench';
import { ReviewWorkbench } from './ReviewWorkbench';
import { AccountingWorkspace } from './AccountingWorkspace';
import { InvoiceRegister } from './InvoiceRegister';
import './style.css';

type Page = 'Overview' | 'Invoices' | 'Imports' | 'Clients' | 'Reports' | 'Settings' | 'Accounting';
const nav = [
  { name: 'Imports', icon: UploadCloud }, { name: 'Invoices', icon: FileText },
  { name: 'Accounting', icon: Scale }, { name: 'Clients', icon: UsersRound }, { name: 'Overview', icon: LayoutDashboard },
  { name: 'Reports', icon: BarChart3 }, { name: 'Settings', icon: Settings2 },
] as const;
const pageLabel = (page: Page) => page === 'Imports' ? 'Import inbox' : page === 'Invoices' ? 'Invoice register' : page;
const isCredit = (r: Invoice) => r.kind === 'credit_memo';
const sum = (rows: Invoice[], field: 'total' | 'tax' | 'subtotal') =>
  rows.reduce((n, r) => n + (isCredit(r) ? -1 : 1) * (r[field] || 0), 0);

function App() {
  const [page, setPage] = useState<Page>('Imports');
  const [rows, setRows] = useState<Invoice[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);
  const [dataPath, setDataPath] = useState('');
  const [selected, setSelected] = useState<Invoice | null>(null);
  const [review, setReview] = useState<Job | null>(null);
  const [notice, setNotice] = useState('');
  const [theme, setTheme] = useState(() => localStorage.getItem('fintrack-theme') || 'light');
  useEffect(() => {document.documentElement.dataset.theme = theme; localStorage.setItem('fintrack-theme', theme);}, [theme]);
  useEffect(() => {
    const shortcuts = (e: KeyboardEvent) => {
      if (!e.altKey || review || selected || /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement)?.tagName || '')) return;
      const item = nav[Number(e.key) - 1];
      if (item) {e.preventDefault(); setPage(item.name);}
    };
    window.addEventListener('keydown', shortcuts); return () => window.removeEventListener('keydown', shortcuts);
  }, [review, selected]);
  const refresh = useCallback(async () => {
    try {
      const [docs, imports, health] = await Promise.all([
        json<Invoice[]>('/documents'), json<Job[]>('/jobs'), json<{data: string}>('/health')
      ]);
      setRows(docs); setJobs(imports); setDataPath(health.data); setReady(true); setError('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Cannot connect to the local worker.'); }
  }, []);
  useEffect(() => {
    let alive = true;
    const start = async () => { for (let i = 0; i < 30 && alive; i++) {
      try { await json('/health'); if (alive) await refresh(); return; }
      catch { await new Promise(resolve => setTimeout(resolve, 1000)); }
    } if (alive) setError('Local worker did not start. Check the setup instructions.'); };
    void start(); return () => { alive = false; };
  }, [refresh]);
  useEffect(() => {
    if (!jobs.some(j => j.state === 'queued' || j.state === 'processing')) return;
    const timer = setInterval(() => {
      void json<Job[]>('/jobs').then(next => {
        setJobs(next);
        if (!next.some(j => j.state === 'queued' || j.state === 'processing')) void refresh();
      }).catch(e => setError(String(e)));
    }, 3000);
    return () => clearInterval(timer);
  }, [jobs, refresh]);
  const openReview = async (job: Job) => {
    try { setReview(await json<Job>('/jobs/' + job.id)); }
    catch (e) { setNotice(String(e)); }
  };
  useEffect(() => { if (!notice) return; const t = setTimeout(() => setNotice(''), 4000); return () => clearTimeout(t); }, [notice]);
  const navigate = (p: Page) => { setPage(p); setSelected(null); setReview(null); };
  const exportFile = async (path = '/export', name = 'Fintrack-report.xlsx') => {
    try { await download(path, name); setNotice('Download prepared.'); }
    catch (e) { setNotice(String(e)); }
  };
  const upload = async (files: File[], auto: boolean, ocrMode: string) => {
    const pdfs = files.filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (!pdfs.length) { setNotice('No PDF files found.'); return; }
    const failures: string[] = [];
    try {
      for (let offset = 0; offset < pdfs.length; offset += 20) {
        const form = new FormData();
        pdfs.slice(offset, offset + 20).forEach(f => form.append('files', f));
        const result = await json<{state: string; error?: string}[]>('/import?auto=' + auto + '&ocr_mode=' + ocrMode, { method: 'POST', body: form });
        failures.push(...result.filter(r => r.state === 'error').map(r => r.error || 'Upload failed'));
        setNotice('Uploading ' + Math.min(offset + 20, pdfs.length) + ' of ' + pdfs.length + ' PDFs…');
      }
      setNotice(failures.length ? failures.length + ' files could not be uploaded: ' + failures[0] : pdfs.length + ' PDFs queued.');
      await refresh();
    } catch (e) { setNotice('Upload interrupted: ' + String(e)); await refresh(); }
  };
  const pending = jobs.filter(j => j.state === 'review').length;
  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><div className="brandmark"><svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><path d="M6 9 20 4l6 3-14 5zM6 15l14-5 6 3-14 5zM6 21l14-5 6 3-14 5z" fill="currentColor"/></svg></div><div><strong>Fintrack</strong><small>Invoice workspace</small></div></div>
      <div className="nav-label">OPERATIONS</div>
      <nav>{nav.map(({name, icon: Icon}, index) => <React.Fragment key={name}>{index === 3 && <div className="nav-section">WORKSPACE</div>}<button title={'Alt+' + (index + 1)} className={'nav-item ' + (page === name ? 'active' : '')} onClick={() => navigate(name)}>
        <Icon size={19}/><span>{pageLabel(name)}</span>{name === 'Imports' && pending > 0 && <b className="nav-count">{pending}</b>}
      </button></React.Fragment>)}</nav>
      <div className="side-bottom"><div className="local-badge"><span className="dot"/> Local workspace</div>
        <div className="profile"><div className="avatar">FT</div><div><b>CA workspace</b><small>Desktop · V2.0</small></div><LockKeyhole size={16}/></div>
      </div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb">Accounting <span>/</span> <b>{pageLabel(page)}</b></div>
        <div className="top-status"><span className={'dot ' + (!ready ? 'muted' : '')}/>{ready ? 'Local service connected' : 'Connecting'}</div></header>
      <div className="content">
        {error && <div className="error-banner"><CircleAlert size={18}/>{error}<button onClick={() => void refresh()}>Retry</button></div>}
        {page === 'Overview' && <Overview rows={rows} jobs={jobs} go={navigate} select={setSelected}/>}
        {page === 'Invoices' && <InvoiceRegister rows={rows} select={setSelected}/>}
        {page === 'Accounting' && <AccountingWorkspace/>}
        {page === 'Imports' && <ImportWorkbench jobs={jobs} upload={upload} review={j => void openReview(j)} process={async ids => {
          try {
            const result = await json<{inserted?: number; remaining?: number; conflicts?: number; error?: string}[]>('/jobs/process', {
              method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(ids)
            });
            setNotice(result.some(r => r.error) ? 'Some files could not be processed.' :
              result.reduce((n, r) => n + (r.inserted || 0), 0) + ' saved; ' +
              result.reduce((n, r) => n + (r.remaining || 0), 0) + ' need review, ' +
              result.reduce((n, r) => n + (r.conflicts || 0), 0) + ' conflicts.');
            await refresh();
          } catch (e) { setNotice(String(e)); }
        }} retry={async id => {
          try { await json('/jobs/' + id + '/retry', {method: 'POST'}); await refresh(); }
          catch (e) { setNotice(String(e)); }
        }}/>}
        {page === 'Clients' && <Clients rows={rows} select={setSelected}/>}
        {page === 'Reports' && <Reports rows={rows} exportFile={exportFile}/>}
        {page === 'Settings' && <Settings path={dataPath} theme={theme} setTheme={setTheme} exportBackup={() => exportFile('/backup', 'Fintrack-backup.zip')}
          restored={async () => { await refresh(); setNotice('Workspace restored. A safety copy was saved locally.'); }}/>}
      </div>
    </main>
    {selected && <Detail row={selected} close={() => setSelected(null)}/>}
    {review && <ReviewWorkbench job={review} close={() => setReview(null)} saved={async () => { setReview(null); setNotice('Review saved.'); await refresh(); }}/>}
    {notice && <div className="toast" role="status">{notice}<button onClick={() => setNotice('')}><X size={16}/></button></div>}
  </div>;
}

function Heading({title, sub, action}: {title: string; sub: string; action?: React.ReactNode}) {
  return <div className="heading"><div><h1>{title}</h1><p>{sub}</p></div>{action}</div>;
}
function Empty({title, sub, action}: {title: string; sub: string; action?: React.ReactNode}) {
  return <div className="empty"><div className="empty-icon"><FileText size={23}/></div><h3>{title}</h3><p>{sub}</p>{action}</div>;
}
function Overview({rows, jobs, go, select}: {rows: Invoice[]; jobs: Job[]; go: (p: Page) => void; select: (r: Invoice) => void}) {
  const credits = rows.filter(isCredit).reduce((a, r) => a + (r.total || 0), 0);
  const clients = new Set(rows.map(r => r.account_id).filter(Boolean)).size;
  const pending = jobs.filter(j => j.state === 'review').length;
  const metrics = [
    {label: 'Net spend', value: money(sum(rows, 'total')), hint: 'After credit notes', icon: Wallet, tone: 'teal'},
    {label: 'Tax recorded', value: money(sum(rows, 'tax')), hint: 'Net tax amount', icon: ShieldCheck, tone: 'blue'},
    {label: 'Documents', value: rows.length.toLocaleString('en-IN'), hint: 'Invoices and credits', icon: FileText, tone: 'violet'},
    {label: 'Clients', value: clients.toString(), hint: 'Unique ad accounts', icon: UsersRound, tone: 'amber'},
  ];
  const months = useMemo(() => {
    const m = new Map<string, number>();
    rows.forEach(r => { if (r.date) { const key = r.date.slice(0, 7); m.set(key, (m.get(key) || 0) + (isCredit(r) ? -1 : 1) * (r.total || 0)); } });
    return [...m.entries()].sort(([a], [b]) => a.localeCompare(b)).slice(-6);
  }, [rows]);
  const max = Math.max(1, ...months.map(([, n]) => Math.abs(n)));
  return <>
    <Heading title="Invoice overview" sub="Your spending and tax activity at a glance." action={<button className="primary" onClick={() => go('Imports')}><Plus size={18}/> Import invoices</button>}/>
    <div className="metrics">{metrics.map(({label, value, hint, icon: Icon, tone}) => <div className="metric" key={label}>
      <div className={'metric-icon ' + tone}><Icon size={20}/></div><div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div><div className="metric-hint">{hint}</div>
    </div>)}</div>
    <div className="overview-grid">
      <section className="panel chart-panel"><div className="panel-head"><div><h2>Spend trend</h2><p>Net spend by document month</p></div><span className="pill">Last 6 months</span></div>
        {months.length ? <div className="bars">{months.map(([month, n]) => <div className="bar-column" key={month}>
          <span className="bar-number">{money(n)}</span><div className="bar" style={{height: Math.max(5, Math.abs(n) / max * 145)}}/>
          <span>{new Date(month + '-01T12:00:00').toLocaleDateString('en', {month: 'short', year: '2-digit'})}</span>
        </div>)}</div> : <div className="chart-empty"><div className="grid-lines"/><BarChart3 size={24}/><span>Spend trends appear after your first import</span></div>}
      </section>
      <section className="panel attention"><div className="panel-head"><div><h2>Workspace activity</h2><p>Items to review</p></div><Activity size={19}/></div>
        <div className="activity-row"><div className="metric-icon teal"><FileCheck2 size={19}/></div><div><b>Awaiting review</b><small>Imported files</small></div><strong>{pending}</strong></div>
        <div className="activity-row"><div className="metric-icon amber"><CircleAlert size={19}/></div><div><b>Import errors</b><small>Files needing attention</small></div><strong>{jobs.filter(j => j.state === 'error').length}</strong></div>
        <div className="activity-row"><div className="metric-icon violet"><ArrowDownToLine size={19}/></div><div><b>Credit notes</b><small>{money(credits)} recorded</small></div><strong>{rows.filter(isCredit).length}</strong></div>
        <button className="text-button" onClick={() => go('Imports')}>Open import inbox <ArrowRight size={16}/></button>
      </section>
    </div>
    <section className="panel recent"><div className="panel-head"><div><h2>Recent documents</h2><p>Latest records in your workspace</p></div>
      <button className="text-button" onClick={() => go('Invoices')}>View register <ArrowRight size={16}/></button></div>
      {rows.length ? <InvoiceTable rows={rows.slice(0, 6)} select={select}/> : <Empty title="Your register is ready" sub="Import your first Meta invoice PDF to populate this workspace." action={<button className="secondary" onClick={() => go('Imports')}><Plus size={16}/> Import PDF</button>}/>}
    </section>
  </>;
}
function InvoiceTable({rows, select}: {rows: Invoice[]; select: (r: Invoice) => void}) {
  return <div className="table-wrap"><table><thead><tr><th>Document</th><th>Client</th><th>Date</th><th>Status</th><th className="right">Amount</th></tr></thead>
    <tbody>{rows.map((r, i) => <tr key={r.id || i} onClick={() => select(r)} tabIndex={0} onKeyDown={e => {if (e.key === 'Enter') select(r);}}>
      <td><b>{r.number || r.transaction_id || 'Missing ID'}</b><small>{!r.number ? 'Transaction reference' : isCredit(r) ? 'Credit memo' : 'Tax invoice'}</small></td><td>{r.account || '—'}</td>
      <td>{dateLabel(r.date)}</td><td><span className={'status ' + (r.status === 'Paid' ? 'paid' : 'other')}>{r.status}</span></td>
      <td className="right amount">{isCredit(r) ? '− ' : ''}{money(r.total)}</td></tr>)}</tbody></table></div>;
}
function Register({rows, select}: {rows: Invoice[]; select: (r: Invoice) => void}) {
  const [search, setSearch] = useState(''); const [kind, setKind] = useState('all'); const [page, setPage] = useState(0);
  const [period, setPeriod] = useState('all'), [sort, setSort] = useState('newest');
  type View = {name: string; search: string; kind: string; period: string; sort: string};
  const [views, setViews] = useState<View[]>(() => {
    try {return JSON.parse(localStorage.getItem('fintrack-register-views') || '[]') as View[];} catch {return [];}
  });
  const [viewName, setViewName] = useState('');
  const saveView = () => {
    const name = viewName.trim(); if (!name) return;
    const next = [...views.filter(v => v.name !== name), {name, search, kind, period, sort}];
    setViews(next); localStorage.setItem('fintrack-register-views', JSON.stringify(next)); setViewName('');
  };
  const periods = [...new Set(rows.map(r => r.date?.slice(0, 7)).filter((v): v is string => !!v))].sort().reverse();
  const filtered = rows.filter(r => (kind === 'all' || r.kind === kind) &&
    (period === 'all' || r.date?.startsWith(period)) &&
    [r.number, r.account, r.account_id, r.gstin, r.transaction_id].join(' ').toLowerCase().includes(search.toLowerCase()))
    .sort((a, b) => sort === 'amount' ? (b.total || 0) - (a.total || 0) :
      (sort === 'oldest' ? 1 : -1) * (a.date || '').localeCompare(b.date || ''));
  const size = 25, index = Math.min(page, Math.max(0, Math.ceil(filtered.length / size) - 1));
  return <><Heading title="Invoice register" sub="Search and inspect your saved documents."/>
    <section className="panel"><div className="toolbar ledger-filters"><label className="search"><Search size={17}/><input placeholder="Search ID, client or GSTIN" value={search} onChange={e => {setSearch(e.target.value); setPage(0);}}/></label>
      <div className="select-wrap"><ListFilter size={16}/><select aria-label="Document type" value={kind} onChange={e => {setKind(e.target.value); setPage(0);}}><option value="all">All types</option><option value="invoice">Invoices</option><option value="credit_memo">Credit memos</option></select></div>
      <div className="select-wrap"><select aria-label="Document month" value={period} onChange={e => {setPeriod(e.target.value); setPage(0);}}>
        <option value="all">All months</option>{periods.map(p => <option key={p} value={p}>{p}</option>)}</select></div>
      <div className="select-wrap"><select aria-label="Sort documents" value={sort} onChange={e => {setSort(e.target.value); setPage(0);}}>
        <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="amount">Highest amount</option></select></div></div>
      <div className="saved-views"><label className="field">Saved view<select defaultValue="" onChange={e => {
        const v = views.find(item => item.name === e.target.value); if (!v) return;
        setSearch(v.search); setKind(v.kind); setPeriod(v.period); setSort(v.sort); setPage(0);
      }}><option value="">Choose view</option>{views.map(v => <option key={v.name}>{v.name}</option>)}</select></label>
        <input aria-label="View name" placeholder="View name" value={viewName} onChange={e => setViewName(e.target.value)}/>
        <button className="secondary" disabled={!viewName.trim()} onClick={saveView}>Save current view</button></div>
      <div className="register-summary"><span>{filtered.length} documents</span><b>{money(sum(filtered, 'total'))} net</b></div>
      {filtered.length ? <InvoiceTable rows={filtered.slice(index * size, (index + 1) * size)} select={select}/> : <Empty title="No documents found" sub="Import a PDF or adjust your search filters."/>}
      <div className="pagination"><span>{filtered.length} documents · Page {index + 1}</span><div><button disabled={!index} onClick={() => setPage(index - 1)}>Previous</button><button disabled={(index + 1) * size >= filtered.length} onClick={() => setPage(index + 1)}>Next</button></div></div>
    </section></>;
}
function Clients({rows, select}: {rows: Invoice[]; select: (r: Invoice) => void}) {
  const [client, setClient] = useState<string | null>(null);
  const groups = new Map<string, Invoice[]>();
  rows.forEach(r => {const key = r.account_id || r.account || 'Unknown'; groups.set(key, [...groups.get(key) || [], r]);});
  return <><Heading title="Clients" sub="Account level spending and document history."/>
    <section className="panel"><div className="panel-head"><h2>Client accounts</h2><span className="pill">{groups.size} accounts</span></div>
      {!groups.size ? <Empty title="No clients yet" sub="Clients are created from approved invoice records."/> : [...groups].map(([id, list]) =>
        <div className="queue-row" key={id}><div className="metric-icon teal"><UsersRound size={19}/></div><div className="grow"><b>{list[0].account || id}</b><small>Account {id} · {list.length} documents</small></div>
          <b>{money(sum(list, 'total'))}</b><button className="secondary" onClick={() => setClient(client === id ? null : id)}><ChevronDown size={16}/></button></div>)}
      {client && <InvoiceTable rows={groups.get(client) || []} select={select}/>}
    </section></>;
}
function Reports({rows, exportFile}: {rows: Invoice[]; exportFile: (path?: string, name?: string) => Promise<void>}) {
  const [month, setMonth] = useState(''), [kind, setKind] = useState('all');
  const filtered = rows.filter(r => (!month || r.date?.startsWith(month)) && (kind === 'all' || r.kind === kind));
  const exportReport = () => {
    const params = new URLSearchParams({kind});
    if (month) {
      const [y, m] = month.split('-').map(Number);
      params.set('start', month + '-01');
      params.set('end', month + '-' + String(new Date(y, m, 0).getDate()).padStart(2, '0'));
    }
    void exportFile('/export?' + params, 'Fintrack-' + (month || 'all') + '.xlsx');
  };
  return <><Heading title="Reports" sub="Export your approved invoice register to Excel."/>
    <section className="panel report-card"><div className="metric-icon teal"><FileSpreadsheet size={22}/></div><h2>Invoice register export</h2>
      <p>Includes document details, amounts and tax values for all approved records.</p>
      <label className="field">Month (blank for all)<input type="month" value={month} onChange={e => setMonth(e.target.value)}/></label>
      <label className="field">Document type<select value={kind} onChange={e => setKind(e.target.value)}>
        <option value="all">All types</option><option value="invoice">Invoices</option><option value="credit_memo">Credit memos</option></select></label>
      <div className="report-stats"><span>{filtered.length} documents</span><b>{money(sum(filtered, 'total'))} net</b></div>
      <button className="primary" disabled={!filtered.length} onClick={exportReport}><ArrowDownToLine size={17}/> Export Excel</button>
    </section></>;
}
function Settings({path, theme, setTheme, exportBackup, restored}: {path: string; theme: string; setTheme: (v: string) => void;
  exportBackup: () => Promise<void>; restored: () => Promise<void>}) {
  const input = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [backup, setBackup] = useState<{latest: string | null; folder: string; error: string | null} | null>(null);
  useEffect(() => {void json<typeof backup>('/backup-status').then(setBackup).catch(() => {});}, []);
  const restore = async (file?: File) => {
    if (!file || !window.confirm('Replace this workspace with the selected backup? A safety copy will be saved first.')) return;
    setBusy(true); setMessage('');
    try {
      const form = new FormData(); form.append('file', file);
      const result = await json<{safety_backup: string}>('/restore', {method: 'POST', body: form});
      setMessage('Safety backup: ' + result.safety_backup); await restored();
    } catch (e) { setMessage(String(e)); }
    finally { setBusy(false); if (input.current) input.current.value = ''; }
  };
  return <><Heading title="Settings" sub="Manage your local workspace and data."/>
    <section className="panel report-card"><div className="metric-icon blue"><LockKeyhole size={20}/></div><h2>Local data</h2>
      <p>Workspace data stays on this device.</p><div className="path">{path || 'Connecting to local service…'}</div>
      <button className="secondary" onClick={() => void exportBackup()}><ArrowDownToLine size={16}/> Export workspace backup</button>
      <input hidden ref={input} type="file" accept=".zip" onChange={e => void restore(e.target.files?.[0])}/>
      <button className="secondary" disabled={busy} onClick={() => input.current?.click()}><FolderOpen size={16}/> {busy ? 'Restoring…' : 'Restore backup'}</button>
      <p className="fine">Backups include the database and source PDFs. Restoring replaces the current workspace.</p>
      <div className="path"><b>Automatic backup</b><p>{backup?.error || backup?.latest || 'Waiting for first backup'}</p>
        <small>{backup?.folder}</small></div>
      <label className="field">Appearance<select value={theme} onChange={e => setTheme(e.target.value)}>
        <option value="light">Light</option><option value="dark">Dark</option></select></label>
      {message && <p role="status">{message}</p>}
    </section></>;
}
function Detail({row: initial, close}: {row: Invoice; close: () => void}) {
  const [row, setRow] = useState(initial);
  const [pdf, setPdf] = useState('');
  const [audit, setAudit] = useState<{action: string; created_at: string; before_json: string | null; after_json: string | null}[]>([]);
  useEffect(() => {
    let alive = true;
    if (initial.id) {
      void json<Invoice>('/documents/' + initial.id).then(r => {if (alive) setRow(r);}).catch(() => {});
      void json<typeof audit>('/documents/' + initial.id + '/audit').then(r => {if (alive) setAudit(r);}).catch(() => {});
    }
    return () => {alive = false;};
  }, [initial.id]);
  useEffect(() => {let url = ''; let alive = true;
    if (row.source) void request('/source/' + row.source).then(r => r.blob()).then(b => {
      if (alive) {url = URL.createObjectURL(b); setPdf(url);}
    }).catch(() => {});
    return () => {alive = false; if (url) URL.revokeObjectURL(url);};
  }, [row]);
  return <div className="overlay" onMouseDown={close}><div className="drawer" onMouseDown={e => e.stopPropagation()}>
    <div className="panel-head"><div><div className="eyebrow">DOCUMENT DETAILS</div><h2>{row.number || row.transaction_id || 'Document'}</h2></div><button className="icon-button" onClick={close}><X size={19}/></button></div>
    <dl className="details">{[['Client', row.account], ['Account ID', row.account_id], ['GSTIN', row.gstin], ['Place of supply', row.supply], ['Date', dateLabel(row.date)], ['Status', row.status], ['Subtotal', money(row.subtotal)], ['IGST', money(row.igst)], ['CGST', money(row.cgst)], ['SGST', money(row.sgst)], ['Tax', money(row.tax)], ['Total', money(row.total)], ['Campaign', row.campaign]].map(([k,v]) => <div key={k}><dt>{k}</dt><dd>{v || '—'}</dd></div>)}</dl>
    {!!row.lines?.length && <LineItems row={row}/>}
    <details className="line-items"><summary>Posting history</summary>
      {audit.length ? audit.map((event, i) => {
        let before: Record<string, unknown> = {}, after: Record<string, unknown> = {};
        try {before = JSON.parse(event.before_json || '{}'); after = JSON.parse(event.after_json || '{}');} catch {}
        const changed = ['number','account','account_id','gstin','date','subtotal','tax','total','igst','cgst','sgst','lines']
          .filter(key => JSON.stringify(before[key]) !== JSON.stringify(after[key]));
        return <div className="line-item" key={i}>
          <b>{event.action === 'auto_posted' ? 'Automatically posted' : 'Reviewed and posted'}</b>
          <small>{new Date(event.created_at).toLocaleString()} · {String(after.review_actor || 'Local automation')}</small>
          {!!after.review_note && <span>{String(after.review_note)}</span>}
          {event.before_json && changed.map(key => <small key={key}>{key}: {key === 'lines' ? 'Campaign lines changed' :
            String(before[key] ?? '—') + ' → ' + String(after[key] ?? '—')}</small>)}</div>;
      }) : <p className="muted-text">No posting history recorded.</p>}
    </details>
    {pdf && <iframe title="Source PDF" src={pdf}/>}
  </div></div>;
}
function LineItems({row}: {row: Invoice}) {
  return <details className="line-items"><summary>Campaign lines ({row.lines?.length || 0})</summary>
    {row.lines?.map((line, i) => <div className="line-item" key={i}>
      <b>{line.campaign}</b><span>{line.ad_set}</span>
      <small>{line.impressions.toLocaleString('en-IN')} impressions · {money(line.amount)}</small>
      {line.date_from && <small>{line.date_from} to {line.date_to || '—'}</small>}
    </div>)}
  </details>;
}
createRoot(document.getElementById('root')!).render(<App/>);
