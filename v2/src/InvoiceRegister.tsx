import React, {useMemo, useState} from 'react';
import * as Dropdown from '@radix-ui/react-dropdown-menu';
import {ArrowDown, ArrowUp, ArrowUpDown, Check, Columns3, Download, Search, X} from 'lucide-react';
import {ColumnDef, flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel,
  getSortedRowModel, RowSelectionState, SortingState, useReactTable, VisibilityState} from '@tanstack/react-table';
import {dateLabel, download, Invoice, money} from './api';

type View = {name: string; search: string; kind: string; period: string; sort: string; visibility?: VisibilityState};
const readViews = (): View[] => {
  try {return JSON.parse(localStorage.getItem('fintrack-register-views') || '[]') as View[];} catch {return [];}
};
const rowKey = (r: Invoice) => r.id || [r.kind, r.number, r.transaction_id].join(':');
const signed = (r: Invoice) => (r.kind === 'credit_memo' ? -1 : 1) * (r.total || 0);
function AllCheck({checked, partial, onChange, label}: {checked: boolean; partial: boolean; onChange: (v: boolean) => void; label: string}) {
  const ref = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => {if (ref.current) ref.current.indeterminate = partial;}, [partial]);
  return <input ref={ref} type="checkbox" aria-label={label} checked={checked} onChange={e => onChange(e.target.checked)}/>;
}

export function InvoiceRegister({rows, select}: {rows: Invoice[]; select: (r: Invoice) => void}) {
  const [search, setSearch] = useState(''), [kind, setKind] = useState('all'), [period, setPeriod] = useState('all');
  const [sorting, setSorting] = useState<SortingState>([{id: 'date', desc: true}]);
  const [visibility, setVisibility] = useState<VisibilityState>(() => {
    try {return JSON.parse(localStorage.getItem('fintrack-register-columns') || '{}');} catch {return {};}
  });
  const [selection, setSelection] = useState<RowSelectionState>({});
  const [pagination, setPagination] = useState({pageIndex: 0, pageSize: 25});
  const [views, setViews] = useState(readViews), [viewName, setViewName] = useState('');
  const [message, setMessage] = useState(''), [exporting, setExporting] = useState(false);
  const periods = useMemo(() => [...new Set(rows.map(r => r.date?.slice(0, 7)).filter((v): v is string => !!v))].sort().reverse(), [rows]);
  const data = useMemo(() => rows.filter(r => (kind === 'all' || r.kind === kind) &&
    (period === 'all' || r.date?.startsWith(period)) &&
    [r.number, r.account, r.account_id, r.gstin, r.transaction_id].join(' ').toLowerCase().includes(search.toLowerCase().trim())),
  [rows, kind, period, search]);
  const columns = useMemo<ColumnDef<Invoice>[]>(() => [
    {id: 'select', enableHiding: false, enableSorting: false, header: ({table}) =>
      <AllCheck label="Select this page" checked={table.getIsAllPageRowsSelected()} partial={table.getIsSomePageRowsSelected()}
        onChange={v => table.toggleAllPageRowsSelected(v)}/>,
      cell: ({row}) => <input type="checkbox" aria-label={'Select ' + (row.original.number || 'document')}
        checked={row.getIsSelected()} onChange={row.getToggleSelectedHandler()}/>},
    {id: 'number', accessorFn: r => r.number || r.transaction_id || '', header: 'Document', enableHiding: false,
      cell: ({row}) => <button className="register-link" onClick={() => select(row.original)}>
        <b>{row.original.number || row.original.transaction_id || 'Missing ID'}</b>
        <small>{row.original.kind === 'credit_memo' ? 'Credit memo' : 'Tax invoice'}</small></button>},
    {id: 'account', accessorFn: r => r.account || '', header: 'Client', cell: ({row}) =>
      <div><b>{row.original.account || '—'}</b><small>{row.original.account_id || ''}</small></div>},
    {id: 'date', accessorFn: r => r.date || '', header: 'Date', cell: ({row}) => dateLabel(row.original.date)},
    {id: 'status', accessorKey: 'status', header: 'Status', cell: ({row}) =>
      <span className={'status ' + (row.original.status === 'Paid' ? 'paid' : 'other')}>{row.original.status}</span>},
    {id: 'gstin', accessorFn: r => r.gstin || '', header: 'GSTIN', cell: ({row}) => row.original.gstin || '—'},
    {id: 'tax', accessorFn: r => r.tax || 0, header: 'Tax', cell: ({row}) => money((row.original.tax || 0) * (row.original.kind === 'credit_memo' ? -1 : 1)),
      meta: {numeric: true}},
    {id: 'total', accessorFn: signed, header: 'Net amount', cell: ({row}) => <b>{money(signed(row.original))}</b>, meta: {numeric: true}},
  ], [select]);
  const table = useReactTable({data, columns, getRowId: rowKey,
    state: {sorting, columnVisibility: visibility, rowSelection: selection, pagination},
    onSortingChange: setSorting, onRowSelectionChange: setSelection, onPaginationChange: setPagination,
    onColumnVisibilityChange: updater => setVisibility(old => {
      const next = typeof updater === 'function' ? updater(old) : updater;
      localStorage.setItem('fintrack-register-columns', JSON.stringify(next)); return next;
    }), getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(), getPaginationRowModel: getPaginationRowModel(),
    autoResetPageIndex: true});
  const chosen = rows.filter(r => selection[rowKey(r)]);
  const reset = () => {setPagination(p => ({...p, pageIndex: 0})); setSelection({});};
  const selectFiltered = () => setSelection(Object.fromEntries(data.map(r => [rowKey(r), true])));
  const exportSelected = async () => {
    setExporting(true); setMessage('');
    try {
      await download('/export/selection', 'Fintrack-selected.xlsx', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(chosen.map(r => r.id).filter(Boolean))});
      setMessage('Selected export prepared.');
    } catch (e) {setMessage(String(e));} finally {setExporting(false);}
  };
  const saveView = () => {
    const name = viewName.trim(); if (!name) return;
    const sort = sorting[0]?.id === 'total' ? 'amount' : sorting[0]?.desc ? 'newest' : 'oldest';
    const next = [...views.filter(v => v.name !== name), {name, search, kind, period, sort, visibility}];
    setViews(next); localStorage.setItem('fintrack-register-views', JSON.stringify(next)); setViewName('');
    setMessage('View saved.');
  };
  return <>
    <div className="work-title"><div><div className="work-kicker">FINANCIAL RECORDS</div><h1>Invoice register</h1>
      <p>Search, compare and export approved documents.</p></div></div>
    <section className="ledger-panel register-panel">
      <div className="register-toolbar">
        <label className="search"><Search size={16}/><input placeholder="Search ID, client or GSTIN" value={search}
          onChange={e => {setSearch(e.target.value); reset();}}/></label>
        <select aria-label="Document type" value={kind} onChange={e => {setKind(e.target.value); reset();}}>
          <option value="all">All types</option><option value="invoice">Invoices</option><option value="credit_memo">Credit memos</option></select>
        <select aria-label="Document month" value={period} onChange={e => {setPeriod(e.target.value); reset();}}>
          <option value="all">All months</option>{periods.map(p => <option key={p}>{p}</option>)}</select>
        <Dropdown.Root><Dropdown.Trigger className="secondary"><Columns3 size={16}/> Columns</Dropdown.Trigger>
          <Dropdown.Portal><Dropdown.Content className="menu-content" align="end" sideOffset={6}>
            <Dropdown.Label className="menu-label">Visible columns</Dropdown.Label>
            {table.getAllLeafColumns().filter(c => c.getCanHide()).map(c =>
              <Dropdown.CheckboxItem className="menu-item" key={c.id} checked={c.getIsVisible()}
                onCheckedChange={v => c.toggleVisibility(!!v)}>
                <span className="menu-check"><Dropdown.ItemIndicator><Check size={14}/></Dropdown.ItemIndicator></span>
                {c.columnDef.header as string}</Dropdown.CheckboxItem>)}
          </Dropdown.Content></Dropdown.Portal></Dropdown.Root>
      </div>
      <details className="register-views"><summary>Saved views</summary><div>
        <select aria-label="Load saved view" defaultValue="" onChange={e => {
          const v = views.find(x => x.name === e.target.value); if (!v) return;
          setSearch(v.search); setKind(v.kind); setPeriod(v.period); reset();
          setSorting([{id: v.sort === 'amount' ? 'total' : 'date', desc: v.sort !== 'oldest'}]);
          if (v.visibility) {setVisibility(v.visibility); localStorage.setItem('fintrack-register-columns', JSON.stringify(v.visibility));}
        }}><option value="">Choose view</option>{views.map(v => <option key={v.name}>{v.name}</option>)}</select>
        <input aria-label="View name" placeholder="View name" value={viewName} onChange={e => setViewName(e.target.value)}/>
        <button className="secondary" disabled={!viewName.trim()} onClick={saveView}>Save view</button></div></details>
      <div className="register-summary"><span>{data.length.toLocaleString('en-IN')} documents</span>
        <b>{money(data.reduce((n, r) => n + signed(r), 0))} net</b></div>
      {!!data.length && <div className="register-selection">
        <button className="text-button" onClick={selectFiltered}>Select all {data.length} filtered</button>
        <span>{chosen.length} selected</span>
        {!!chosen.length && <><button className="text-button" onClick={() => setSelection({})}><X size={14}/> Clear</button>
          <button className="secondary" disabled={exporting || chosen.length > 10000} onClick={() => void exportSelected()}>
            <Download size={15}/> Export selected</button></>}
      </div>}
      {message && <div className="register-message" role="status">{message}<button aria-label="Dismiss" onClick={() => setMessage('')}><X size={14}/></button></div>}
      <div className="table-wrap"><table className="register-table"><thead>{table.getHeaderGroups().map(group =>
        <tr key={group.id}>{group.headers.map(h => <th key={h.id} className={['tax','total'].includes(h.id) ? 'right' : ''}>
          {h.column.getCanSort() ? <button className="sort-button" onClick={h.column.getToggleSortingHandler()}>
            {flexRender(h.column.columnDef.header, h.getContext())}
            {h.column.getIsSorted() === 'asc' ? <ArrowUp size={13}/> : h.column.getIsSorted() === 'desc' ? <ArrowDown size={13}/> : <ArrowUpDown size={13}/>}
          </button> : flexRender(h.column.columnDef.header, h.getContext())}</th>)}</tr>)}</thead>
        <tbody>{table.getRowModel().rows.map(row => <tr key={row.id} data-selected={row.getIsSelected()}>
          {row.getVisibleCells().map(cell => <td key={cell.id} className={['tax','total'].includes(cell.column.id) ? 'right amount' : ''}>
            {flexRender(cell.column.columnDef.cell, cell.getContext())}</td>)}</tr>)}</tbody></table></div>
      {!data.length && <div className="ledger-empty"><b>No documents found</b><p>Import a PDF or adjust the filters.</p></div>}
      <div className="pagination"><span>Page {pagination.pageIndex + 1} of {Math.max(1, table.getPageCount())}</span><div>
        <select aria-label="Rows per page" value={pagination.pageSize} onChange={e => table.setPageSize(Number(e.target.value))}>
          {[25, 50, 100].map(n => <option key={n} value={n}>{n} / page</option>)}</select>
        <button disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}>Previous</button>
        <button disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}>Next</button></div></div>
    </section>
  </>;
}
