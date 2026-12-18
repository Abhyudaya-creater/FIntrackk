import { invoke, isTauri } from '@tauri-apps/api/core';

export type Invoice = {
  id?: string; source?: string; kind: 'invoice' | 'credit_memo'; number: string | null;
  account: string | null; account_id: string | null; gstin: string | null; pan: string | null;
  supply: string | null; date: string | null; date_text: string | null; transaction_id: string | null;
  payment_method: string | null; status: string; campaign: string | null; impressions: number | string | null;
  state_code?: string | null; product_type?: string | null; hsn_sac?: string | null;
  biller_gstin?: string | null; biller_pan?: string | null;
  igst?: number | null; cgst?: number | null; sgst?: number | null;
  lines?: {line_number: number; campaign: string; ad_set: string; impressions: number;
    amount: number | null; date_from: string | null; date_to: string | null}[];
  warnings?: string[];
  review_reasons?: string[];
  printed_total?: number | null; source_pages?: number[]; page_count?: number;
  locations?: Record<string, {page: number; x: number; y: number; w: number; h: number}[]>;
  subtotal: number | null; tax: number | null; total: number | null;
};
export type Job = { id: string; filename: string; source: string; state: string; error: string | null; records: Invoice[];
  review_reason?: string | null; review_count?: number;
  inserted_count: number; skipped_count: number; auto_process: number };
type Connection = { url: string; token: string };
let connection: Promise<Connection> | undefined;
function connect() {
  if (!connection) connection = isTauri()
    ? invoke<Connection>('worker_connection')
    : Promise.resolve({ url: 'http://127.0.0.1:8765', token: 'fintrack-dev-local' });
  return connection;
}
export async function request(path: string, options: RequestInit = {}) {
  const { url, token } = await connect();
  const headers = new Headers(options.headers);
  headers.set('Authorization', 'Bearer ' + token);
  const response = await fetch(url + path, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Request failed (' + response.status + ')');
  }
  return response;
}
export async function json<T>(path: string, options?: RequestInit): Promise<T> {
  return (await request(path, options)).json() as Promise<T>;
}
export async function download(path: string, name: string, options?: RequestInit) {
  const url = URL.createObjectURL(await (await request(path, options)).blob());
  const a = document.createElement('a');
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export const money = (paise: number | null | undefined) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format((paise || 0) / 100);
export const dateLabel = (date: string | null) => date
  ? new Date(date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
