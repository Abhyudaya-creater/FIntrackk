# Fintrack V2 — upgrade proposal

Status: initial implementation, 17 December 2026. The existing application remains the production version. See [Running V2](IMPLEMENTATION.md) for setup, implemented features and remaining work.

## Direction

Build a Windows-first, offline invoice workspace for CA teams. Keep local data and Excel workflows. Make reconciliation, trustworthy totals and rapid review the primary improvements.

Recommended candidate: Tauri 2 desktop shell, React + TypeScript UI, Python worker for PDF processing and reporting, SQLite storage. Use a narrow typed local IPC contract; package the Python worker with the installer. Prototype packaging and IPC before committing to this stack. Tauri uses a system webview, so include an offline WebView2 installation strategy. Restrict commands and file access using capabilities. [Architecture](https://v2.tauri.app/concept/architecture/) · [Sidecars](https://v2.tauri.app/develop/sidecar/) · [Security](https://v2.tauri.app/security/) · [Webview requirements](https://v2.tauri.app/reference/webview-versions/)

Alternative: PySide6 with Qt Widgets or Qt Quick and Python services. Prefer this if maintaining a single language and simpler process integration matters more than web UI flexibility. Review Qt licensing and distribution obligations. [Qt for Python deployment](https://doc.qt.io/qtforpython-6/deployment/index.html) · [Qt licensing](https://doc.qt.io/qtforpython-6.8/)

Avoid cloud hosting, accounts and mandatory AI for the initial release. Consider them only with a defined multiuser or remote access need.

## Screen design

| Screen | Proposed experience |
|---|---|
| Overview | Date and client filters; gross spend, credits, net spend and tax cards with definitions; monthly trend; exceptions and recent imports. Drill into matching records. |
| Invoice register | Search by invoice, account and transaction; sortable paginated table; saved filters; configurable columns; side detail panel with source PDF and adjustments. |
| Import inbox | File picker and real drag and drop; progress and cancel; per-file results; duplicate detection; side-by-side PDF and extracted fields; highlight missing values; approve valid rows and resolve exceptions. |
| Clients | Group by account ID and show account name, GSTIN, invoice history, tax and reconciliation status. Merge only through an explicit review. |
| Reconciliation | Link credit notes to original invoices, compare payments and amounts, flag unmatched documents and discrepancies, record reviewer decisions. |
| Reports | Preview selected data and totals; reusable export presets; monthly and client summaries; clearly label gross, credits and net. |
| Settings | Data location, backup and restore, import rules, export defaults, diagnostics and version. |

Use a consistent navigation rail, restrained color, clear hierarchy, keyboard access, visible focus, scalable text and high contrast status labels. Support laptop widths and Windows display scaling. Provide empty, loading, error and recovery states. Default to light mode; add dark mode after core workflows.

## Data and correctness

- Separate clients, ad accounts, documents, document lines, adjustments, import jobs, source files and audit events. Use stable IDs and foreign keys. An invoice number alone cannot identify a credit note.
- Store currency and integer minor units; parse and round with Decimal using documented rules. Track subtotal, each tax component and total separately. Validate reconciliation within an explicit tolerance. Preserve original extracted values and manual corrections.
- Store normalized dates and original display text. Define timezone and fiscal-year reporting rules. Group clients by account ID rather than name.
- Identify documents using document type and a stable document identifier; use source hashes as an additional duplicate signal. Resolve ambiguous matches manually. Confirm credit sign and tax treatment with the CA before reporting net amounts.
- Retain all campaign and ad set lines with parent links. Avoid treating the first line as the entire invoice. Keep document totals distinct from line totals.
- Use versioned migrations, transactions, indexes and an import audit trail. Preserve source provenance with controlled local file retention. Do not silently discard extraction failures.
- Use SQLite backup API for consistent snapshots; validate integrity and schema before restore, create a safety backup, close connections and reopen all consumers. [SQLite backup](https://sqlite.org/backup.html) · [Python Decimal](https://docs.python.org/3/library/decimal.html)

## Processing

Extract text first using the existing Python approach; detect layouts and record field provenance. Add optional local OCR for scanned pages with explicit review of uncertain fields. OCR needs an engine and language data. [Tesseract documentation](https://tesseract-ocr.github.io/tessdoc/Installation.html)

Run parsing off the UI thread with bounded workers, cancellation and per-file error handling. Persist job state for recovery. Keep database writes transactional and owned by the backend. Treat imported PDF text as untrusted; never execute it. Do not send invoices to external services. Optional AI assistance would require a separate privacy decision and human review.

## Migration and release

Use a separate V2 data directory and application identity. Offer an explicit import from a copy of the V1 database; never rewrite V1. Validate counts, amounts and identifiers, report conflicts and preserve a rollback path. Exclude real client documents from source control. Protect local data through OS permissions and optional encryption after assessing key recovery.

## Delivery sequence

1. Define accounting rules with the CA and collect anonymized representative PDFs, including credit notes and layout variants.
2. Prove desktop packaging, offline startup, IPC and a representative import on Windows. Choose Tauri or PySide6 after the prototype.
3. Build the database, migration, validation and safe backup/restore foundation.
4. Deliver import review, register and client screens. Add regression fixtures for extraction and totals.
5. Deliver dashboard, reconciliation and Excel reports with consistent filters.
6. Validate installer, accessibility, large batches, recovery and V1 migration on copies. Pilot with the CA before replacing V1.

## Acceptance targets

- No V1 files or data changed by V2 installation or migration.
- Every imported document is accounted for as accepted, duplicate, rejected or awaiting review.
- Gross, credit, net and tax totals reconcile across dashboard and workbook for the same filters.
- Failed restore leaves the existing database usable; backup recovery is demonstrated.
- Benchmark representative batches and register latency on the target PC before setting performance budgets.

See [Current gaps](CURRENT_GAPS.md) for the source findings behind these priorities.
