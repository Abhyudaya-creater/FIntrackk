"""
core/database.py

Database class — all SQLite operations for the invoice dashboard.
Uses sqlite3.Row as row_factory so rows support both index and column-name access.
"""
import logging
import sqlite3
from typing import Optional

from pydantic import ValidationError

from config import DB_PATH, DB_COLS
from core.schema import InvoiceRecord

logger = logging.getLogger(__name__)


def _summarize_validation_error(e: ValidationError) -> str:
    """Turn a pydantic ValidationError into one short, human-readable line
    (used as the skip 'reason' string surfaced in the Import screen/log)."""
    first = e.errors()[0]
    field = ".".join(str(p) for p in first["loc"]) or "record"
    return f"validation failed: {field} — {first['msg']}"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    account_id      TEXT UNIQUE NOT NULL,
    gstin           TEXT,
    pan             TEXT,
    place_of_supply TEXT,
    state_code      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS invoices (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id          INTEGER REFERENCES companies(id),
    account_name        TEXT,
    account_id          TEXT,
    customer_gstin      TEXT,
    customer_pan        TEXT,
    place_of_supply     TEXT,
    state_code          TEXT,
    customer_state      TEXT,
    tax_invoice_id      TEXT UNIQUE NOT NULL,
    document_type       TEXT DEFAULT 'invoice',
    document_date       TEXT,
    transaction_id      TEXT,
    payment_method      TEXT,
    payment_status      TEXT,
    biller_entity       TEXT,
    biller_gstin        TEXT,
    biller_pan          TEXT,
    biller_address      TEXT,
    product_type        TEXT,
    hsn_sac_code        TEXT,
    campaign_name       TEXT,
    ad_set_details      TEXT,
    campaign_date_range TEXT,
    impressions         REAL,
    subtotal_amount     REAL,
    igst_amount         REAL,
    total_paid_amount   REAL,
    month_name          TEXT,
    year                INTEGER,
    imported_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS invoice_line_items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id    INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    line_number   INTEGER,
    campaign_name TEXT,
    ad_set_name   TEXT,
    impressions   REAL,
    amount        REAL,
    date_from     TEXT,
    date_to       TEXT
);

CREATE TABLE IF NOT EXISTS import_log (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name         TEXT,
    records_inserted  INTEGER DEFAULT 0,
    records_skipped   INTEGER DEFAULT 0,
    status            TEXT DEFAULT 'success',
    error_message     TEXT,
    imported_at       TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


class Database:
    """Wraps a single SQLite connection and exposes all data-access methods."""

    def __init__(self) -> None:
        """Connect, set row_factory, run _init_schema()."""
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self) -> None:
        """Execute the DDL above. Safe to call on every connect."""
        try:
            self.conn.executescript(_SCHEMA)
            self.conn.commit()
        except sqlite3.Error as e:
            logger.error("Failed to initialize schema: %s", e)
            raise

    def upsert_company(self, account_id: str, name: str, gstin: Optional[str],
                        pan: Optional[str], place_of_supply: Optional[str],
                        state_code: Optional[str]) -> int:
        """Insert company if account_id not seen before; return its id either way."""
        try:
            self.conn.execute(
                "INSERT OR IGNORE INTO companies "
                "(name, account_id, gstin, pan, place_of_supply, state_code) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, account_id, gstin, pan, place_of_supply, state_code),
            )
            self.conn.commit()
            row = self.conn.execute(
                "SELECT id FROM companies WHERE account_id = ?", (account_id,)
            ).fetchone()
            return int(row["id"])
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("upsert_company failed: %s", e)
            raise

    def insert_invoice(self, data: dict) -> tuple[bool, str]:
        """
        Validate one parsed invoice record against InvoiceRecord (see
        core/schema.py) and insert it. Returns (True, tax_invoice_id) on
        success, (False, reason_str) on a validation failure, duplicate, or
        DB error. Also calls upsert_company() to keep companies table
        current. Validation runs before any DB side effect, so an invalid
        record never creates a phantom company row.
        """
        try:
            record = InvoiceRecord.model_validate(data)
        except ValidationError as e:
            return False, _summarize_validation_error(e)

        clean = record.model_dump()
        tax_invoice_id = clean["tax_invoice_id"]

        try:
            company_id = self.upsert_company(
                account_id=clean.get("account_id") or "",
                name=clean.get("account_name") or "",
                gstin=clean.get("customer_gstin"),
                pan=clean.get("customer_pan"),
                place_of_supply=clean.get("place_of_supply"),
                state_code=clean.get("state_code"),
            )
            columns = ["company_id"] + DB_COLS + [
                "document_type", "month_name", "year",
            ]
            values = [company_id] + [clean.get(c) for c in DB_COLS] + [
                clean.get("document_type", "invoice"),
                clean.get("month_name"),
                clean.get("year"),
            ]
            placeholders = ", ".join("?" for _ in columns)
            sql = f"INSERT INTO invoices ({', '.join(columns)}) VALUES ({placeholders})"
            self.conn.execute(sql, values)
            self.conn.commit()
            return True, tax_invoice_id
        except sqlite3.IntegrityError:
            self.conn.rollback()
            return False, "duplicate"
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("insert_invoice failed: %s", e)
            return False, str(e)

    def insert_line_items(self, invoice_id: int, items: list[dict]) -> None:
        """Bulk-insert campaign line items for one invoice."""
        try:
            self.conn.executemany(
                "INSERT INTO invoice_line_items "
                "(invoice_id, line_number, campaign_name, ad_set_name, "
                "impressions, amount, date_from, date_to) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        invoice_id,
                        item.get("line_number"),
                        item.get("campaign_name"),
                        item.get("ad_set_name"),
                        item.get("impressions"),
                        item.get("amount"),
                        item.get("date_from"),
                        item.get("date_to"),
                    )
                    for item in items
                ],
            )
            self.conn.commit()
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("insert_line_items failed: %s", e)
            raise

    def log_import(self, file_name: str, inserted: int, skipped: int,
                    status: str = "success", error_message: Optional[str] = None) -> None:
        """Append a row to import_log."""
        try:
            self.conn.execute(
                "INSERT INTO import_log (file_name, records_inserted, "
                "records_skipped, status, error_message) VALUES (?, ?, ?, ?, ?)",
                (file_name, inserted, skipped, status, error_message),
            )
            self.conn.commit()
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("log_import failed: %s", e)
            raise

    def fetch_invoices(self, month: Optional[str] = None, year: Optional[int] = None,
                        company: Optional[str] = None, status: Optional[str] = None,
                        doc_type: Optional[str] = None) -> list:
        """Return filtered invoices ordered by document_date DESC."""
        clauses, params = [], []
        if month:
            clauses.append("month_name = ?")
            params.append(month)
        if year:
            clauses.append("year = ?")
            params.append(year)
        if company:
            clauses.append("account_name LIKE ?")
            params.append(f"%{company}%")
        if status:
            clauses.append("payment_status = ?")
            params.append(status)
        if doc_type:
            clauses.append("document_type = ?")
            params.append(doc_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM invoices {where} ORDER BY document_date DESC"
        return self.conn.execute(sql, params).fetchall()

    def fetch_dashboard_kpis(self) -> dict:
        """Return aggregate KPI numbers computed from the invoices table."""
        row = self.conn.execute(
            """
            SELECT
                COUNT(*) AS total_invoices,
                COALESCE(SUM(total_paid_amount), 0) AS total_spend,
                COALESCE(SUM(subtotal_amount), 0) AS total_subtotal,
                COALESCE(SUM(igst_amount), 0) AS total_igst,
                SUM(CASE WHEN payment_status = 'Paid' THEN 1 ELSE 0 END) AS paid_count,
                SUM(CASE WHEN payment_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
                SUM(CASE WHEN payment_status = 'Credit Memo' THEN 1 ELSE 0 END) AS credit_memo_count
            FROM invoices
            """
        ).fetchone()
        clients_count = self.conn.execute(
            "SELECT COUNT(*) AS c FROM companies"
        ).fetchone()["c"]
        return {
            "total_invoices": row["total_invoices"],
            "total_spend": row["total_spend"],
            "total_subtotal": row["total_subtotal"],
            "total_igst": row["total_igst"],
            "total_clients": clients_count,
            "paid_count": row["paid_count"] or 0,
            "failed_count": row["failed_count"] or 0,
            "credit_memo_count": row["credit_memo_count"] or 0,
        }

    def fetch_monthly_spend(self, limit_months: int = 6) -> list[dict]:
        """Return list of {month_name, year, total_spend} for the last N months."""
        rows = self.conn.execute(
            """
            SELECT month_name, year, SUM(total_paid_amount) AS total_spend
            FROM invoices
            WHERE month_name IS NOT NULL AND year IS NOT NULL
            GROUP BY year, month_name
            ORDER BY year DESC,
                CASE month_name
                    WHEN 'January' THEN 1 WHEN 'February' THEN 2 WHEN 'March' THEN 3
                    WHEN 'April' THEN 4 WHEN 'May' THEN 5 WHEN 'June' THEN 6
                    WHEN 'July' THEN 7 WHEN 'August' THEN 8 WHEN 'September' THEN 9
                    WHEN 'October' THEN 10 WHEN 'November' THEN 11 WHEN 'December' THEN 12
                    ELSE 0
                END DESC
            LIMIT ?
            """,
            (limit_months,),
        ).fetchall()
        result = [dict(r) for r in rows]
        result.reverse()
        return result

    def fetch_client_spend(self) -> list[dict]:
        """Return list of {account_name, total_spend, invoice_count} ordered DESC."""
        rows = self.conn.execute(
            """
            SELECT account_name,
                   SUM(total_paid_amount) AS total_spend,
                   COUNT(*) AS invoice_count
            FROM invoices
            GROUP BY account_name
            ORDER BY total_spend DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def fetch_clients(self) -> list:
        """Return all companies with their aggregated invoice stats."""
        return self.conn.execute(
            """
            SELECT c.id, c.name, c.account_id, c.gstin, c.pan,
                   COUNT(i.id) AS invoice_count,
                   COALESCE(SUM(i.total_paid_amount), 0) AS total_spend,
                   COALESCE(SUM(i.igst_amount), 0) AS total_igst,
                   MAX(i.document_date) AS last_invoice_date
            FROM companies c
            LEFT JOIN invoices i ON i.company_id = c.id
            GROUP BY c.id
            ORDER BY total_spend DESC
            """
        ).fetchall()

    def fetch_import_log(self, limit: int = 50) -> list:
        """Return most recent import_log rows, newest first."""
        return self.conn.execute(
            "SELECT * FROM import_log ORDER BY imported_at DESC LIMIT ?", (limit,)
        ).fetchall()

    def distinct_values(self, column: str) -> list:
        """Return sorted distinct non-null values for a given invoices column."""
        if column not in DB_COLS + ["month_name", "year", "document_type", "payment_status"]:
            raise ValueError(f"Unknown column: {column}")
        rows = self.conn.execute(
            f"SELECT DISTINCT {column} FROM invoices WHERE {column} IS NOT NULL "
            f"ORDER BY {column}"
        ).fetchall()
        return [r[column] for r in rows]

    def get_setting(self, key: str, default: str = "") -> str:
        """Read a value from app_settings. Return default if key not found."""
        row = self.conn.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        """Upsert a value into app_settings."""
        try:
            self.conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self.conn.commit()
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("set_setting failed: %s", e)
            raise

    def delete_invoice(self, invoice_id: int) -> None:
        """Hard-delete one invoice (and its line items via CASCADE)."""
        try:
            self.conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
            self.conn.commit()
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("delete_invoice failed: %s", e)
            raise

    def clear_all_data(self) -> None:
        """Delete all rows from all tables (used by Settings → Clear all data)."""
        try:
            for table in ("invoice_line_items", "invoices", "companies", "import_log"):
                self.conn.execute(f"DELETE FROM {table}")
            self.conn.commit()
        except sqlite3.Error as e:
            self.conn.rollback()
            logger.error("clear_all_data failed: %s", e)
            raise

    def close(self) -> None:
        """Close the SQLite connection."""
        self.conn.close()
