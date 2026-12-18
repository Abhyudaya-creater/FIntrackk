import React, {useCallback, useEffect, useRef, useState} from 'react';
import {ArrowDownToLine, Link2, LockKeyhole, RefreshCw, UploadCloud} from 'lucide-react';
import {json, money, request} from './api';

type Doc = {id: string; kind: string; number: string; account: string | null; account_id: string | null;
  gstin: string | null; date: string | null; total: number; tax: number; subtotal: number};
type Bank = {id: string; reference: string; date: string; amount: number; matched: number};
type Gst = {id: string; invoice_number: string; gstin: string; subtotal: number; tax: number; total: number; invoice_id: string | null};
type Payment = {bank_id: string; invoice_id: string; amount: number};
type Data = {documents: Doc[]; periods: {month: string; reason: string}[];
  credits: {credit_id: string; invoice_id: string; reason: string}[]; bank: Bank[]; payments: Payment[];
  gst: Gst[]; events: {action: string; actor: string; reason: string; created_at: string}[];
  posting: {action: string; count: number}[];
  quality: {document_id: string; fields: Record<string, boolean>; correct: boolean; automatic: boolean}[]};
type Tab = 'Credits' | 'Payments' | 'GST' | 'Periods' | 'Quality' | 'Activity';

const templates = {bank: 'reference,date,amount\nBANK-001,2026-01-15,1250.00\n',
  gst: 'invoice_id,gstin,subtotal,tax,total\n'};
function template(kind: 'bank' | 'gst') {
  const url = URL.createObjectURL(new Blob([templates[kind]], {type: 'text/csv'}));
  const a = document.createElement('a'); a.href = url; a.download = 'fintrack-' + kind + '-template.csv'; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function AccountingWorkspace() {
  const [data, setData] = useState<Data | null>(null), [tab, setTab] = useState<Tab>('Credits');
  const [actor, setActor] = useState(() => localStorage.getItem('fintrack-operator') || ''), [reason, setReason] = useState(''), [message, setMessage] = useState('');
  const [first, setFirst] = useState(''), [invoice, setInvoice] = useState(''), [amount, setAmount] = useState('');
  const [month, setMonth] = useState(''), [busy, setBusy] = useState(false);
  const [verified, setVerified] = useState({number: '', gstin: '', subtotal: '', tax: '', total: ''});
  const file = useRef<HTMLInputElement>(null);
  const load = useCallback(async () => {try {setData(await json<Data>('/accounting'));} catch (e) {setMessage(String(e));}}, []);
  useEffect(() => {void load();}, [load]);
  const mutate = async (path: string, body: object) => {
    if (!actor.trim() || !reason.trim()) {setMessage('Enter an operator name and reason first.'); return;}
    localStorage.setItem('fintrack-operator', actor.trim());
    setBusy(true); setMessage('');
    try {
      await json('/accounting/' + path, {method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({...body, actor, reason})});
      setMessage('Saved locally.'); setFirst(''); setInvoice(''); setAmount(''); setReason(''); await load();
    } catch (e) {setMessage(String(e));} finally {setBusy(false);}
  };
  const importFile = async (kind: 'bank' | 'gst', selected?: File) => {
    if (!selected) return;
    if (!actor.trim() || !reason.trim()) {setMessage('Enter an operator name and reason first.'); return;}
    setBusy(true); const form = new FormData(); form.append('file', selected);
    try {
      const params = new URLSearchParams({actor, reason});
      const r = await (await request('/accounting/import/' + kind + '?' + params, {method: 'POST', body: form})).json() as {added: number; skipped: number};
      setMessage(r.added + ' imported, ' + r.skipped + ' duplicates skipped.'); setReason(''); await load();
    } catch (e) {setMessage(String(e));} finally {setBusy(false); if (file.current) file.current.value = '';}
  };
  const changeTab = (next: Tab) => {setTab(next); setFirst(''); setInvoice(''); setAmount(''); setMessage('');};
  if (!data) return <div className="ledger-empty">{message || 'Loading accounting workspace…'}</div>;
  const invoices = data.documents.filter(d => d.kind === 'invoice');
  const credits = data.documents.filter(d => d.kind === 'credit_memo');
  const chosenCredit = credits.find(c => c.id === first);
  const candidates = tab === 'Credits' && chosenCredit ? invoices.filter(i => i.account_id && i.account_id === chosenCredit.account_id) : invoices;
  const selectedGst = data.gst.find(g => g.id === first);
  const gstCandidates = selectedGst ? invoices.filter(i => i.number?.toUpperCase() === selectedGst.invoice_number &&
    i.gstin?.toUpperCase() === selectedGst.gstin && i.total === selectedGst.total && i.tax === selectedGst.tax && i.subtotal === selectedGst.subtotal) : [];
  const options = tab === 'Credits' ? credits.filter(c => !data.credits.some(l => l.credit_id === c.id)).map(c => [c.id, c.number + ' · ' + money(c.total)])
    : tab === 'Payments' ? data.bank.filter(b => b.matched < b.amount).map(b => [b.id, b.reference + ' · ' + money(b.amount - b.matched) + ' available'])
    : data.gst.filter(g => !g.invoice_id).map(g => [g.id, g.invoice_number + ' · ' + money(g.total)]);
  const submit = () => {
    if (tab === 'Credits') void mutate('credit', {credit_id: first, invoice_id: invoice});
    if (tab === 'Payments') void mutate('payment', {bank_id: first, invoice_id: invoice, amount: Math.round(Number(amount) * 100)});
    if (tab === 'GST') void mutate('gst-match', {entry_id: first, invoice_id: invoice});
  };
  return <div className="workbench finance-workbench">
    <div className="work-title"><div><div className="work-kicker">LOCAL CONTROLS</div><h1>Accounting controls</h1>
      <p>Reconcile records, close periods and inspect activity.</p></div>
      <button className="secondary" onClick={() => void load()}><RefreshCw size={16}/> Refresh</button></div>
    <div className="inbox-summary">{(['Credits','Payments','GST','Periods','Quality','Activity'] as Tab[]).map(t =>
      <button key={t} className={tab === t ? 'active' : ''} onClick={() => changeTab(t)}>{t}</button>)}</div>
    {tab !== 'Activity' && tab !== 'Quality' && <section className="ledger-panel finance-form">
      <div className="field-grid"><label className="field">Operator name<input value={actor} onChange={e => setActor(e.target.value)} placeholder="Name for local audit log"/></label>
        <label className="field">Reason<input value={reason} onChange={e => setReason(e.target.value)} placeholder="Reason for this action"/></label></div>
      <p className="muted-text">Operator names are recorded locally and are not authenticated.</p>
      {tab === 'Periods' ? <div className="command-group"><label className="field">Accounting month
        <input type="month" value={month} onChange={e => setMonth(e.target.value)}/></label>
        <button className="primary" disabled={busy || !month} onClick={() => void mutate('period', {month, locked: true})}><LockKeyhole size={16}/> Lock month</button></div>
      : <>
        {(tab === 'Payments' || tab === 'GST') && <div className="command-group">
          <input hidden ref={file} type="file" accept=".csv,text/csv" onChange={e => void importFile(tab === 'GST' ? 'gst' : 'bank', e.target.files?.[0])}/>
          <button className="secondary" disabled={busy} onClick={() => file.current?.click()}><UploadCloud size={16}/> Import CSV</button>
          <button className="text-button" onClick={() => template(tab === 'GST' ? 'gst' : 'bank')}><ArrowDownToLine size={16}/> CSV template</button></div>}
        <div className="field-grid"><label className="field">{tab === 'Credits' ? 'Credit memo' : tab === 'Payments' ? 'Bank entry' : 'GST entry'}
          <select value={first} onChange={e => {
            const id = e.target.value; setFirst(id); setInvoice(''); setAmount('');
            if (tab === 'Credits') {
              const credit = credits.find(c => c.id === id);
              const matches = invoices.filter(i => i.account_id && i.account_id === credit?.account_id && i.number === credit?.number);
              if (matches.length === 1) setInvoice(matches[0].id);
            } else if (tab === 'GST') {
              const entry = data.gst.find(g => g.id === id);
              const matches = invoices.filter(i => i.number?.toUpperCase() === entry?.invoice_number &&
                i.gstin?.toUpperCase() === entry?.gstin && i.total === entry?.total && i.tax === entry?.tax && i.subtotal === entry?.subtotal);
              if (matches.length === 1) setInvoice(matches[0].id);
            } else if (tab === 'Payments') {
              const bank = data.bank.find(b => b.id === id);
              if (bank) setAmount(((bank.amount - bank.matched) / 100).toFixed(2));
            }
          }}>
            <option value="">Choose entry</option>{options.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
          <label className="field">Invoice<select value={invoice} onChange={e => setInvoice(e.target.value)}>
            <option value="">Choose invoice</option>{(tab === 'GST' ? gstCandidates : candidates).map(d =>
              <option key={d.id} value={d.id}>{d.number} · {d.account} · {money(d.total)}</option>)}</select></label>
          {tab === 'Payments' && <label className="field">Allocation in INR<input type="number" min=".01" step=".01" value={amount}
            onChange={e => setAmount(e.target.value)} placeholder="Amount"/></label>}</div>
        <button className="primary" disabled={busy || !first || !invoice || (tab === 'Payments' && !(Number(amount) > 0))}
          onClick={submit}><Link2 size={16}/> {tab === 'Credits' ? 'Link credit' : 'Match entry'}</button>
      </>}
    </section>}
    {tab === 'Quality' && <section className="ledger-panel finance-form">
      <p className="muted-text">Enter values independently verified against the source PDF. Metrics cover only labelled invoices.</p>
      <div className="field-grid"><label className="field">Operator name<input value={actor} onChange={e => setActor(e.target.value)}/></label>
        <label className="field">Verification reason<input value={reason} onChange={e => setReason(e.target.value)}/></label>
        <label className="field">Invoice<select value={first} onChange={e => {setFirst(e.target.value);
          setVerified({number: '', gstin: '', subtotal: '', tax: '', total: ''});}}>
          <option value="">Choose invoice</option>{invoices.map(i => <option key={i.id} value={i.id}>{i.number} · {i.account}</option>)}</select></label>
        {(['number','gstin','subtotal','tax','total'] as const).map(k => <label className="field" key={k}>
          Verified {k}{['subtotal','tax','total'].includes(k) ? ' (INR)' : ''}
          <input value={verified[k]} onChange={e => setVerified({...verified, [k]: e.target.value})}/></label>)}</div>
      <button className="primary" disabled={busy || !first || Object.values(verified).some(v => !v.trim())} onClick={() => {
        const values = [verified.subtotal, verified.tax, verified.total].map(v => Math.round(Number(v) * 100));
        if (values.some(v => !Number.isSafeInteger(v) || v < 0)) {setMessage('Enter valid INR amounts.'); return;}
        void mutate('quality', {document_id: first, expected: {number: verified.number, gstin: verified.gstin,
          subtotal: values[0], tax: values[1], total: values[2]}});
      }}>Save verified values</button>
    </section>}
    {message && <div className="reconcile-strip unbalanced" role="status">{message}</div>}
    <section className="ledger-panel"><div className="ledger-toolbar"><b>{tab === 'Activity' ? 'Audit activity' : tab + ' records'}</b></div>
      <div className="table-wrap"><table><thead><tr><th>Record</th><th>Details</th><th>State</th><th></th></tr></thead><tbody>
        {tab === 'Credits' && credits.map(c => {const link = data.credits.find(l => l.credit_id === c.id);
          return <tr key={c.id}><td>{c.number}</td><td>{c.account} · {money(c.total)}</td><td>{link ? 'Linked to ' + (invoices.find(i => i.id === link.invoice_id)?.number || '') : 'Unlinked'}</td>
            <td>{link && <button className="text-button" disabled={busy} onClick={() => void mutate('reverse', {kind: 'credit', first: c.id})}>Reverse</button>}</td></tr>;})}
        {tab === 'Payments' && data.bank.map(b => <React.Fragment key={b.id}><tr><td>{b.reference}</td><td>{b.date} · {money(b.amount)}</td>
          <td>{money(b.amount - b.matched)} unmatched</td><td></td></tr>
          {data.payments.filter(p => p.bank_id === b.id).map(p => <tr key={p.invoice_id}><td>↳ {invoices.find(i => i.id === p.invoice_id)?.number}</td>
            <td>{money(p.amount)}</td><td>Matched</td><td><button className="text-button" onClick={() => void mutate('reverse',
              {kind: 'payment', first: b.id, second: p.invoice_id})}>Reverse</button></td></tr>)}</React.Fragment>)}
        {tab === 'GST' && data.gst.map(g => <tr key={g.id}><td>{g.invoice_number}</td><td>{g.gstin} · {money(g.total)}</td>
          <td>{g.invoice_id ? 'Matched' : 'Unmatched'}</td><td>{g.invoice_id && <button className="text-button"
            onClick={() => void mutate('reverse', {kind: 'gst', first: g.id})}>Reverse</button>}</td></tr>)}
        {tab === 'Periods' && data.periods.map(p => <tr key={p.month}><td>{p.month}</td><td>{p.reason}</td><td>Locked</td>
          <td><button className="text-button" onClick={() => void mutate('period', {month: p.month, locked: false})}>Unlock</button></td></tr>)}
        {tab === 'Quality' && data.quality.map(q => <tr key={q.document_id}><td>{invoices.find(i => i.id === q.document_id)?.number}</td>
          <td>{Object.entries(q.fields).filter(([,ok]) => !ok).map(([k]) => k).join(', ') || 'All five fields match'}</td>
          <td>{q.correct ? 'Match' : 'Mismatch'} · {q.automatic ? 'Auto posted' : 'Reviewed'}</td><td></td></tr>)}
        {tab === 'Activity' && data.events.map((e, i) => <tr key={i}><td>{e.action}</td><td>{e.actor} · {e.reason}</td><td>{new Date(e.created_at).toLocaleString()}</td><td></td></tr>)}
      </tbody></table></div>
      <div className="ledger-empty muted-text">{(tab === 'Credits' ? credits : tab === 'Payments' ? data.bank :
        tab === 'GST' ? data.gst : tab === 'Periods' ? data.periods : tab === 'Quality' ? data.quality : data.events).length === 0 ? 'No records yet.' : ''}</div>
      {tab === 'Quality' && <div className="register-summary"><span>{data.quality.length} verified invoices</span>
        <b>{data.quality.filter(q => q.correct).length} fully matching · {data.quality.filter(q => q.automatic && !q.correct).length} incorrect auto posts</b></div>}
      {tab === 'Activity' && <div className="register-summary"><span>Posting activity</span>
        <b>{data.posting.map(p => p.action + ': ' + p.count).join(' · ') || 'No postings'}</b></div>}
    </section>
  </div>;
}
