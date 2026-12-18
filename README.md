# Meta Ads Invoice Dashboard

An offline desktop app for a Chartered Accountant to import, store, view, filter,
and export Meta Ads tax invoice PDFs into a structured Excel report. Fully
offline — no internet, no cloud, no login. All data is stored locally in SQLite.

## 1. One-time setup

### Option A — Windows installer (recommended for the CA)

Double-click `MetaAdsInvoiceDashboard_Setup.exe` and click through the install
wizard. No Python, no command line, no admin rights required — it installs
per-user under `%LOCALAPPDATA%\Programs\Meta Ads Invoice Dashboard\` and adds
Start Menu / optional Desktop shortcuts. Launch it from the Start Menu like
any other Windows app. To remove it later, use "Uninstall Meta Ads Invoice
Dashboard" in the Start Menu, or Windows Settings → Apps — your invoices are
kept even after uninstalling (see section 7).

### Option B — Run from source (for development)

1. Install Python 3.10 or later from https://python.org (check "Add to PATH" during install).
2. Open a terminal in this folder and install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Launch the app:
   ```
   python main.py
   ```

When run this way, the app creates `data/invoices.db` and `data/exports/`
inside the project folder automatically on first run.

## 2. How to use each screen

- **Dashboard** — KPI summary, monthly spend chart, client spend chart, and the
  10 most recent invoices.
- **Invoices** — every invoice with all 25 fields. Filter by month, year,
  company, status, or document type. Double-click a row for full details,
  select rows to delete, or export the filtered set to Excel.
- **Clients** — one row per advertiser account. Click a client to see their
  invoice history below.
- **Import PDFs** — click the drop zone to browse for PDF invoices. Click
  "Parse Selected Files" to extract data and preview it, then "Confirm & Save
  to DB" once you've checked the preview looks right.
- **Export** — filter by month range, year, company, and status, choose sheet
  options, then click "Export Excel" to save a formatted .xlsx workbook.
- **Settings** — set your firm name (shown in exports), back up or restore the
  database, clear all data, and set export defaults.

Typical workflow: **Import → Invoices (verify) → Export**.

## 3. What the 25 columns mean

| Column | Meaning |
|---|---|
| Account Name/Details | The Meta Ads account name/card label being billed |
| Account ID | Meta's numeric account identifier |
| Customer GSTIN / PAN | Your client's tax IDs (always Maharashtra, state code 27) |
| Place of Supply / State Code / Customer State | Client's registered tax jurisdiction |
| Tax Invoice ID | Unique invoice number, e.g. ADS486-000000 |
| Document Date | Invoice issue date and time |
| Transaction ID | Meta's payment transaction reference |
| Payment Method / Status | How and whether the invoice was paid |
| Biller Entity/GSTIN/PAN/Address | Facebook India Online Services Pvt. Ltd. (fixed) |
| Product Type / HSN/SAC Code | Ad product classification and its tax code |
| Campaign Name / Ad Set Details / Campaign Date Range | First campaign line item on the invoice |
| Impressions | Total ad impressions billed |
| Subtotal Amount | Taxable value before GST |
| IGST Amount (18%) | Integrated GST charged — this is your ITC claim |
| Total Paid Amount | Subtotal + IGST |

## 4. Credit memo handling

Some Meta invoices bundle a credit memo (refund/adjustment) as the last page
of the same PDF. The app parses the tax invoice and the credit memo as two
separate records. The credit memo shares the same Tax Invoice ID as the
original invoice, so when both are imported, the credit memo is correctly
**skipped as a duplicate** — only the original paid invoice is kept in the
database. This is expected behaviour, not a bug.

## 5. Building the installer (for developers)

This produces the `MetaAdsInvoiceDashboard_Setup.exe` mentioned in section 1,
Option A. Two steps:

1. **Bundle the app into a single .exe with PyInstaller:**
   ```
   pip install -r requirements-dev.txt
   pyinstaller --onefile --windowed --name "MetaAdsInvoiceDashboard" --icon assets/icon.ico --add-data "assets;assets" main.py
   ```
   Output: `dist/MetaAdsInvoiceDashboard.exe`. This alone is runnable
   standalone (no Python needed), but has no Start Menu entry or uninstaller.

2. **Wrap it into a Windows installer with Inno Setup** (free, from
   https://jrsoftware.org/isinfo.php, or `winget install JRSoftware.InnoSetup`):
   ```
   ISCC installer.iss
   ```
   Output: `Output/MetaAdsInvoiceDashboard_Setup.exe` — this is the file to
   hand to the CA. It installs per-user (no admin rights needed), adds Start
   Menu/Desktop shortcuts, and registers a proper uninstaller.

Note: the app detects whether it's running frozen (via PyInstaller) or from
source, and stores its database under `%LOCALAPPDATA%\MetaAdsInvoiceDashboard\`
in the frozen case — see `config.py`. This avoids write-permission issues if
installed under `Program Files`, and matters if you change the install
location in `installer.iss`.

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| "No extractable text in {file}" | The PDF is a scanned image, not a text PDF. Re-export or re-print the invoice as a text-based PDF. |
| A PDF imports but a campaign/field shows "Not Found" | Meta occasionally changes invoice layout slightly; the value couldn't be matched. Check the source PDF manually for that field. |
| App won't start / ModuleNotFoundError | Run `pip install -r requirements.txt` again inside the same Python environment you're using to run `python main.py`. |
| Duplicate invoice not imported | This is expected — `Tax Invoice ID` is unique. Check Import PDFs screen log for "skipped" count. |
| Export fails with a permissions error | Choose a different save folder (e.g. Desktop) — the original location may be read-only or open in Excel already. |

## 7. File locations

- **If installed via the .exe installer:** database at
  `%LOCALAPPDATA%\MetaAdsInvoiceDashboard\invoices.db`, default export folder
  at `%LOCALAPPDATA%\MetaAdsInvoiceDashboard\exports\`. Uninstalling the app
  does **not** delete this folder, so your invoices are safe even if you
  reinstall or upgrade later.
- **If run from source** (`python main.py`): database at `data/invoices.db`,
  default export folder at `data/exports/`, both inside the project folder.
- Settings (firm name, export defaults) are stored inside the database itself.
