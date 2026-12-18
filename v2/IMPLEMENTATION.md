# Running Fintrack V2

V2 is a separate local application. It does not read or modify the V1 database. The current implementation includes the desktop shell, workspace UI, local API, SQLite storage, PDF import and review, register, clients, Excel export and workspace backup/restore.

## Prerequisites

Windows: Node.js, Python 3.11, and for desktop development Rust with the MSVC toolchain, Microsoft C++ Build Tools and WebView2. See [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).

From the `v2` directory:

~~~powershell
npm.cmd install
py -3.11 -m venv backend/.venv311
./backend/.venv311/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd run desktop
~~~

For browser based development without Rust:

~~~powershell
./scripts/dev-browser.ps1
~~~

Open http://127.0.0.1:1420. Browser development uses `v2/workspace-data`; the desktop app uses its own application data directory shown in Settings. The fixed development token is for loopback development only. Desktop launches with a random token.

## Windows release

With the prerequisites installed, run `./scripts/package-windows.ps1`. It packages the Python worker and builds the desktop executable. Keep both executables in `src-tauri/target/release` together. Compile `scripts/fintrack.iss` with Inno Setup to create the per-user installer. WebView2 must be available on the target PC; plan a WebView2 installer for offline machines before distribution.

## Processing and data

PDF extraction runs in one background process at reduced priority. Each file is limited to 25 MB and 250 pages. Choose a folder to import PDFs recursively; uploads are sent in batches of 20. Automatic processing is enabled by default: complete, reconciled paid invoices are saved, duplicates are skipped, and exceptions and credit memos remain in the review queue. Select all awaiting review to process eligible records together. The review dialog also supports selecting all or saving a subset. Amounts are stored in paise. Credit memos are represented separately and subtracted in the overview and Excel export.

Text is extracted directly where available. Image-only pages use bundled Tesseract English fast data by default. Choose Enhanced before upload to use PP-OCRv6 Small on CPU with two ONNX threads. OCR records always require review because recognition confidence cannot guarantee financial accuracy. Models are included in the packaged worker; processing requires no network connection.

The importer extracts campaign and ad set lines, their date ranges, impressions and amounts. These appear in document details and the Campaign lines worksheet. Customer and biller GSTINs are distinguished. Missing fields and mismatched totals are flagged for review. If the printed invoice ID is absent, a transaction reference can identify the record without inventing an invoice ID.

## Sample review

On 17 December 2026, 36 PDFs were sampled across the three folders in the supplied collection of 3,140 PDFs. The initial parser missed two invoice IDs, one set of financial totals and five customer GSTINs in that sample. One sampled PDF included a credit memo. The review also showed multiple campaign and ad set rows. The sample was used to guide the changes; the entire collection has not been processed or reconciled.

To profile a local collection without printing customer data, run `scripts/profile-invoices.py` with the folder path using the backend Python environment. It samples 12 files per folder by default.

Backups are ZIP files containing a SQLite snapshot and source PDFs. Restore validates the archive and database, saves a safety database copy in the workspace and retains existing source files. Keep an independent backup before migration or restore.

## Remaining work

- Validate extraction against representative anonymized PDFs and confirm credit identity and tax rules with the CA.
- Improve scanned document layout extraction, add richer report presets and V1 migration.
- Add server side pagination for very large registers and measure performance on the target laptop.
- Finish Windows desktop compilation and installer validation on a machine with the Rust and MSVC toolchain.

## Offline accounting controls

Open Accounting to link credit memos, allocate bank payments, match GST entries, lock months and inspect the local activity log. Matching changes can be reversed with a reason while the affected periods are open. Operator names are self reported; they do not authenticate users.

Bank CSV columns: `reference,date,amount` (ISO date and positive INR). GST CSV columns: `invoice_id,gstin,subtotal,tax,total` (INR). Download templates from the Accounting screen. Map your bank or GST statement into these columns before importing. GST matching requires an exact ID, GSTIN and amount match.

Quality metrics compare independently entered verified values with posted invoices. They cover only the labelled sample and do not establish accuracy across all invoices. Imports interrupted by an application restart are queued again. Automatic local backups run at most once per 24 hours when workspace data changes; backups are unencrypted and remain on the same device. Copy backups to a separate protected drive for device failure recovery and manage disk space in the backup folder.

Use `./scripts/package-windows.ps1 -Installer` with Rust/MSVC, WebView2 and Inno Setup on PATH to build the installer. The installed app requires WebView2 on the target PC.
