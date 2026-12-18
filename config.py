"""
config.py — All global constants. Import from here everywhere else.
Never hardcode paths, column names, or colours in screen files.
"""
import os
import sys

APP_NAME: str = "Meta Ads Invoice Dashboard"
APP_VERSION: str = "1.0.0"
CA_FIRM: str = "CA Firm Name"          # overridable from Settings screen

# Shown in tables/exports for a field that genuinely isn't present in the
# source PDF (e.g. some invoice templates omit the customer's GSTIN/PAN
# entirely), instead of a blank cell or the literal text "None".
NA_PLACEHOLDER: str = "N/A"

# Paths.
# When frozen by PyInstaller, __file__ resolves to a temporary extraction
# folder that is wiped after every run, so persistent data must live in a
# per-user writable folder instead (the install folder, e.g. Program Files,
# is often not writable without admin rights).
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", BASE_DIR), "MetaAdsInvoiceDashboard")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, "data")

DB_PATH: str = os.path.join(DATA_DIR, "invoices.db")
EXPORTS_DIR: str = os.path.join(DATA_DIR, "exports")

# ── The 25 output columns (exact names, exact order) ──────────────────────────
# These must match the xlsx output headers produced by ExcelExporter.
COLUMNS: list[str] = [
    "Account Name/Details",
    "Account ID",
    "Customer GSTIN",
    "Customer PAN",
    "Place of Supply",
    "State Code",
    "Customer State",
    "Tax Invoice ID",
    "Document Date",
    "Transaction ID",
    "Payment Method",
    "Payment Status",
    "Biller Entity",
    "Biller GSTIN",
    "Biller PAN",
    "Biller Address",
    "Product Type",
    "HSN/SAC Code",
    "Campaign Name",
    "Ad Set Details",
    "Campaign Date Range",
    "Impressions",
    "Subtotal Amount",
    "IGST Amount (18%)",
    "Total Paid Amount",
]

# Maps each xlsx column header to its SQLite column name (same index order)
DB_COLS: list[str] = [
    "account_name",
    "account_id",
    "customer_gstin",
    "customer_pan",
    "place_of_supply",
    "state_code",
    "customer_state",
    "tax_invoice_id",
    "document_date",
    "transaction_id",
    "payment_method",
    "payment_status",
    "biller_entity",
    "biller_gstin",
    "biller_pan",
    "biller_address",
    "product_type",
    "hsn_sac_code",
    "campaign_name",
    "ad_set_details",
    "campaign_date_range",
    "impressions",
    "subtotal_amount",
    "igst_amount",
    "total_paid_amount",
]

COL_MAP: dict[str, str] = dict(zip(COLUMNS, DB_COLS))   # "Account Name/Details" → "account_name"

# Preferred column widths for the on-screen Treeview (pixels)
COL_WIDTHS: dict[str, int] = {
    "Account Name/Details": 220,
    "Account ID": 160,
    "Customer GSTIN": 160,
    "Customer PAN": 120,
    "Place of Supply": 120,
    "State Code": 80,
    "Customer State": 90,
    "Tax Invoice ID": 160,
    "Document Date": 170,
    "Transaction ID": 280,
    "Payment Method": 130,
    "Payment Status": 100,
    "Biller Entity": 260,
    "Biller GSTIN": 150,
    "Biller PAN": 110,
    "Biller Address": 320,
    "Product Type": 100,
    "HSN/SAC Code": 110,
    "Campaign Name": 320,
    "Ad Set Details": 340,
    "Campaign Date Range": 300,
    "Impressions": 100,
    "Subtotal Amount": 120,
    "IGST Amount (18%)": 130,
    "Total Paid Amount": 130,
}

# ── Colour scheme ──────────────────────────────────────────────────────────────
# Modern SaaS palette (professional/enterprise look). Every screen reads
# colours exclusively from this dict, so changing values here re-themes the
# whole app — no screen file hardcodes a hex colour.
COLOUR: dict[str, str] = {
    "accent":       "#2563EB",   # primary blue — header, buttons, active nav
    "accent_hover": "#1D4ED8",
    "accent_soft":  "#EFF6FF",   # soft blue tint — active sidebar item bg, KPI icon bg
    "sidebar_bg":   "#FFFFFF",
    "card_bg":      "#FFFFFF",
    "page_bg":      "#F5F7FB",
    "border":       "#E5E7EB",
    "border_dark":  "#94A3B8",   # darker border for KPI cards — stands out from the page bg
    "text_dark":    "#111827",   # text primary
    "text_mid":     "#6B7280",   # text secondary
    "text_light":   "#9CA3AF",
    "success":      "#10B981",
    "success_soft": "#D1FAE5",
    "warning":      "#F97316",
    "warning_soft": "#FFEDD5",
    "danger":       "#EF4444",
    "danger_soft":  "#FEE2E2",
    "row_paid":     "#ECFDF5",   # Light green — Paid rows
    "row_failed":   "#FEF2F2",   # Light red — Failed rows
    "row_credit":   "#FFF7ED",   # Light amber — Credit Memo rows
    "row_alt":      "#F9FAFB",   # Alternate row tint
    "chart_blue":   "#2563EB",   # Monthly spend bar
    "chart_green":  "#10B981",
    "chart_amber":  "#F97316",
    "chart_purple": "#7C3AED",
    "chart_purple_soft": "#EDE9FE",
    "chart_coral":  "#EF4444",
    "chart_grey":   "#9CA3AF",
}

# ── Biller constants (hardcoded from Meta invoices) ───────────────────────────
BILLER: dict[str, str] = {
    "entity":  "Facebook India Online Services Pvt. Ltd.",
    "gstin":   os.getenv("FINTRACK_BILLER_GSTIN", ""),
    "pan":     os.getenv("FINTRACK_BILLER_PAN", ""),
    "address": os.getenv("FINTRACK_BILLER_ADDRESS", ""),
}
