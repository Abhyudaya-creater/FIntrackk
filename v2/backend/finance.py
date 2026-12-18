"""Local accounting controls. All mutations use the workspace SQLite database."""
import csv
import io
import json
import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS period_locks (month TEXT PRIMARY KEY, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS credit_links (
            credit_id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bank_entries (
            id TEXT PRIMARY KEY, reference TEXT UNIQUE NOT NULL, date TEXT NOT NULL, amount INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS payment_matches (
            bank_id TEXT NOT NULL, invoice_id TEXT NOT NULL, amount INTEGER NOT NULL,
            PRIMARY KEY(bank_id,invoice_id));
        CREATE TABLE IF NOT EXISTS gst_entries (
            id TEXT PRIMARY KEY, invoice_number TEXT NOT NULL, gstin TEXT NOT NULL,
            subtotal INTEGER NOT NULL, tax INTEGER NOT NULL, total INTEGER NOT NULL,
            UNIQUE(invoice_number,gstin));
        CREATE TABLE IF NOT EXISTS gst_matches (entry_id TEXT PRIMARY KEY, invoice_id TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS finance_events (
            id INTEGER PRIMARY KEY, action TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL,
            details TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
        CREATE TABLE IF NOT EXISTS quality_labels (
            document_id TEXT PRIMARY KEY, expected TEXT NOT NULL, actor TEXT NOT NULL);
    """)


def month_of(value):
    if not isinstance(value, str) or not re.match(r"^\d{4}-\d{2}-\d{2}", value):
        raise ValueError("A valid document date is required.")
    try:
        return date.fromisoformat(value[:10]).strftime("%Y-%m")
    except ValueError:
        raise ValueError("A valid document date is required.") from None


def require_open(db, value):
    month = month_of(value)
    if db.execute("SELECT 1 FROM period_locks WHERE month=?", (month,)).fetchone():
        raise ValueError(f"Accounting period {month} is locked.")


def event(db, action, actor, reason, details):
    if not isinstance(actor, str) or not isinstance(reason, str):
        raise ValueError("Enter an operator name and reason.")
    actor, reason = (actor or "").strip(), (reason or "").strip()
    if not actor or not reason or len(actor) > 100 or len(reason) > 500:
        raise ValueError("Enter an operator name and reason (up to 100 and 500 characters).")
    db.execute("INSERT INTO finance_events(action,actor,reason,details) VALUES (?,?,?,?)",
               (action, actor, reason, json.dumps(details)))


def money_paise(value):
    try:
        amount = Decimal(value)
        scaled = amount * 100
        if not amount.is_finite() or scaled != scaled.to_integral_value() or not 0 <= scaled <= 10**15:
            raise ValueError("Amounts must be nonnegative INR with at most two decimal places.")
        return int(scaled)
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid INR amount.") from None


class Finance:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def doc(db, document_id, kind):
        row = db.execute("SELECT * FROM documents WHERE id=? AND kind=?", (document_id, kind)).fetchone()
        if not row:
            raise ValueError(f"{kind.replace('_', ' ').title()} not found.")
        return row

    def overview(self):
        with self.store.connect() as db:
            docs = [dict(r) for r in db.execute(
                "SELECT id,kind,number,account,account_id,date,total,tax,payload FROM documents ORDER BY date DESC")]
            for d in docs:
                payload = json.loads(d.pop("payload"))
                d["number"] = payload.get("number") or payload.get("transaction_id") or d["number"]
                d["gstin"] = payload.get("gstin")
            labels = []
            for row in db.execute("""SELECT q.*,d.payload, EXISTS(SELECT 1 FROM audit_events a
                WHERE a.document_id=q.document_id AND a.action='auto_posted') AS automatic
                FROM quality_labels q JOIN documents d ON d.id=q.document_id"""):
                expected, actual = json.loads(row["expected"]), json.loads(row["payload"])
                fields = {k: actual.get(k) == v for k, v in expected.items()}
                labels.append({"document_id": row["document_id"], "fields": fields,
                               "correct": all(fields.values()), "automatic": bool(row["automatic"])})
            return {"documents": docs, "quality": labels,
                    "periods": [dict(r) for r in db.execute("SELECT * FROM period_locks ORDER BY month DESC")],
                    "credits": [dict(r) for r in db.execute("SELECT * FROM credit_links")],
                    "bank": [dict(r) for r in db.execute("""SELECT b.*, COALESCE(SUM(p.amount),0) AS matched
                        FROM bank_entries b LEFT JOIN payment_matches p ON p.bank_id=b.id GROUP BY b.id ORDER BY b.date DESC""")],
                    "payments": [dict(r) for r in db.execute("SELECT * FROM payment_matches")],
                    "gst": [dict(r) for r in db.execute("""SELECT g.*, m.invoice_id FROM gst_entries g
                        LEFT JOIN gst_matches m ON m.entry_id=g.id ORDER BY g.invoice_number""")],
                    "events": [dict(r) for r in db.execute("""SELECT action,actor,reason,created_at FROM finance_events
                        ORDER BY id DESC LIMIT 100""")],
                    "posting": [dict(r) for r in db.execute("SELECT action,COUNT(*) AS count FROM audit_events GROUP BY action")]}

    def period(self, month, locked, actor, reason):
        if not isinstance(month, str) or not re.fullmatch(r"\d{4}-\d{2}", month):
            raise ValueError("Use a valid month.")
        month_of(month + "-01")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if locked:
                db.execute("INSERT OR REPLACE INTO period_locks VALUES (?,?)", (month, reason))
            else:
                db.execute("DELETE FROM period_locks WHERE month=?", (month,))
            event(db, "period_locked" if locked else "period_unlocked", actor, reason, {"month": month})

    def link_credit(self, credit_id, invoice_id, actor, reason):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            credit = self.doc(db, credit_id, "credit_memo")
            invoice = self.doc(db, invoice_id, "invoice")
            require_open(db, credit["date"])
            require_open(db, invoice["date"])
            if not credit["account_id"] or credit["account_id"] != invoice["account_id"]:
                raise ValueError("Credit and invoice must belong to the same account.")
            existing = db.execute("SELECT invoice_id FROM credit_links WHERE credit_id=?", (credit_id,)).fetchone()
            if existing:
                raise ValueError("This credit is already linked.")
            allocated = db.execute("""SELECT COALESCE(SUM(d.total),0) FROM credit_links c
                JOIN documents d ON d.id=c.credit_id WHERE c.invoice_id=?""", (invoice_id,)).fetchone()[0]
            paid = db.execute("SELECT COALESCE(SUM(amount),0) FROM payment_matches WHERE invoice_id=?", (invoice_id,)).fetchone()[0]
            if allocated + credit["total"] + paid > invoice["total"]:
                raise ValueError("Credits and payments would exceed the invoice total. Resolve the overpayment first.")
            db.execute("INSERT INTO credit_links VALUES (?,?,?)", (credit_id, invoice_id, reason))
            event(db, "credit_linked", actor, reason, {"credit_id": credit_id, "invoice_id": invoice_id})

    def match_payment(self, bank_id, invoice_id, amount, actor, reason):
        if type(amount) is not int or amount <= 0:
            raise ValueError("Enter a positive payment amount in paise.")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            invoice = self.doc(db, invoice_id, "invoice")
            bank = db.execute("SELECT * FROM bank_entries WHERE id=?", (bank_id,)).fetchone()
            if not bank:
                raise ValueError("Bank entry not found.")
            require_open(db, invoice["date"])
            require_open(db, bank["date"])
            used = db.execute("SELECT COALESCE(SUM(amount),0) FROM payment_matches WHERE bank_id=?", (bank_id,)).fetchone()[0]
            paid = db.execute("SELECT COALESCE(SUM(amount),0) FROM payment_matches WHERE invoice_id=?", (invoice_id,)).fetchone()[0]
            credits = db.execute("""SELECT COALESCE(SUM(d.total),0) FROM credit_links c
                JOIN documents d ON d.id=c.credit_id WHERE c.invoice_id=?""", (invoice_id,)).fetchone()[0]
            if used + amount > bank["amount"] or paid + amount > invoice["total"] - credits:
                raise ValueError("Allocation exceeds the bank balance or invoice balance after linked credits.")
            if db.execute("SELECT 1 FROM payment_matches WHERE bank_id=? AND invoice_id=?", (bank_id, invoice_id)).fetchone():
                raise ValueError("This bank entry is already matched to that invoice.")
            db.execute("INSERT INTO payment_matches VALUES (?,?,?)", (bank_id, invoice_id, amount))
            event(db, "payment_matched", actor, reason, {"bank_id": bank_id, "invoice_id": invoice_id, "amount": amount})

    def import_csv(self, kind, content, actor, reason):
        headers = {"bank": {"reference", "date", "amount"},
                   "gst": {"invoice_id", "gstin", "subtotal", "tax", "total"}}
        if kind not in headers:
            raise ValueError("Choose bank or GST CSV.")
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
        if not reader.fieldnames or not headers[kind].issubset(reader.fieldnames):
            raise ValueError("CSV needs columns: " + ", ".join(sorted(headers[kind])))
        rows = list(reader)
        if not rows or len(rows) > 10000:
            raise ValueError("CSV must contain 1 to 10,000 rows.")
        added = skipped = 0
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                if kind == "bank":
                    reference, day = (row.get("reference") or "").strip(), (row.get("date") or "").strip()
                    month_of(day)
                    amount = money_paise(row.get("amount"))
                    if not reference or amount <= 0:
                        raise ValueError("Bank reference and positive amount are required.")
                    old = db.execute("SELECT date,amount FROM bank_entries WHERE reference=?", (reference,)).fetchone()
                    if old:
                        if tuple(old) != (day, amount):
                            raise ValueError("A bank reference already exists with different data.")
                        skipped += 1
                    else:
                        db.execute("INSERT INTO bank_entries VALUES (?,?,?,?)", (str(uuid.uuid4()), reference, day, amount))
                        added += 1
                else:
                    number, gstin = (row.get("invoice_id") or "").strip().upper(), (row.get("gstin") or "").strip().upper()
                    amounts = tuple(money_paise(row.get(k)) for k in ("subtotal", "tax", "total"))
                    if not number or not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", gstin) or amounts[0] + amounts[1] != amounts[2]:
                        raise ValueError("GST rows need an invoice ID, GSTIN and reconciled amounts.")
                    old = db.execute("SELECT subtotal,tax,total FROM gst_entries WHERE invoice_number=? AND gstin=?",
                                     (number, gstin)).fetchone()
                    if old:
                        if tuple(old) != amounts:
                            raise ValueError("A GST entry already exists with different amounts.")
                        skipped += 1
                    else:
                        db.execute("INSERT INTO gst_entries VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), number, gstin, *amounts))
                        added += 1
            event(db, kind + "_imported", actor, reason, {"added": added, "skipped": skipped})
        return {"added": added, "skipped": skipped}

    def match_gst(self, entry_id, invoice_id, actor, reason):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            invoice = self.doc(db, invoice_id, "invoice")
            require_open(db, invoice["date"])
            entry = db.execute("SELECT * FROM gst_entries WHERE id=?", (entry_id,)).fetchone()
            payload = json.loads(invoice["payload"])
            if not entry or (payload.get("number") or "").upper() != entry["invoice_number"] or (
                payload.get("gstin") or "").upper() != entry["gstin"] or any(
                invoice[k] != entry[k] for k in ("subtotal", "tax", "total")):
                raise ValueError("Invoice ID, GSTIN and amounts must match exactly.")
            if db.execute("SELECT 1 FROM gst_matches WHERE entry_id=? OR invoice_id=?", (entry_id, invoice_id)).fetchone():
                raise ValueError("GST entry or invoice is already matched.")
            db.execute("INSERT INTO gst_matches VALUES (?,?)", (entry_id, invoice_id))
            event(db, "gst_matched", actor, reason, {"entry_id": entry_id, "invoice_id": invoice_id})

    def reverse(self, kind, first, second, actor, reason):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if kind == "credit":
                link = db.execute("SELECT invoice_id FROM credit_links WHERE credit_id=?", (first,)).fetchone()
                if not link:
                    raise ValueError("Credit link not found.")
                require_open(db, self.doc(db, first, "credit_memo")["date"])
                require_open(db, self.doc(db, link[0], "invoice")["date"])
                db.execute("DELETE FROM credit_links WHERE credit_id=?", (first,))
            elif kind == "payment":
                if not db.execute("SELECT 1 FROM payment_matches WHERE bank_id=? AND invoice_id=?", (first, second)).fetchone():
                    raise ValueError("Payment match not found.")
                require_open(db, self.doc(db, second, "invoice")["date"])
                require_open(db, db.execute("SELECT date FROM bank_entries WHERE id=?", (first,)).fetchone()[0])
                db.execute("DELETE FROM payment_matches WHERE bank_id=? AND invoice_id=?", (first, second))
            elif kind == "gst":
                link = db.execute("SELECT invoice_id FROM gst_matches WHERE entry_id=?", (first,)).fetchone()
                if not link:
                    raise ValueError("GST match not found.")
                require_open(db, self.doc(db, link[0], "invoice")["date"])
                db.execute("DELETE FROM gst_matches WHERE entry_id=?", (first,))
            else:
                raise ValueError("Unknown match type.")
            event(db, kind + "_reversed", actor, reason, {"first": first, "second": second})

    def label(self, document_id, expected, actor, reason):
        keys = {"number", "gstin", "subtotal", "tax", "total"}
        if not isinstance(expected, dict) or set(expected) != keys:
            raise ValueError("Provide all five verified fields.")
        if not all(isinstance(expected[k], str) and expected[k].strip() for k in ("number", "gstin")) or any(
            type(expected[k]) is not int or expected[k] < 0 for k in ("subtotal", "tax", "total")):
            raise ValueError("Verified fields must contain IDs and nonnegative amounts in paise.")
        if expected["subtotal"] + expected["tax"] != expected["total"]:
            raise ValueError("Verified amounts must reconcile.")
        expected["number"] = expected["number"].strip().upper()
        expected["gstin"] = expected["gstin"].strip().upper()
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.doc(db, document_id, "invoice")
            old = db.execute("SELECT expected FROM quality_labels WHERE document_id=?", (document_id,)).fetchone()
            db.execute("INSERT OR REPLACE INTO quality_labels VALUES (?,?,?)",
                       (document_id, json.dumps(expected), actor))
            event(db, "quality_labelled", actor, reason, {"document_id": document_id,
                  "previous": json.loads(old[0]) if old else None, "expected": expected})
