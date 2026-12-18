import json
import re
import sqlite3
import zipfile
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from finance import initialize, require_open, month_of


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.files = self.folder / "sources"
        self.files.mkdir(exist_ok=True)
        self.path = self.folder / "workspace.db"
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, number TEXT NOT NULL,
                    account TEXT, account_id TEXT, date TEXT, status TEXT,
                    subtotal INTEGER, tax INTEGER, total INTEGER, source TEXT,
                    payload TEXT NOT NULL, UNIQUE(kind, number)
                );
                CREATE INDEX IF NOT EXISTS doc_date ON documents(date DESC);
                CREATE INDEX IF NOT EXISTS doc_account ON documents(account_id);
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, filename TEXT NOT NULL, source TEXT NOT NULL,
                    state TEXT NOT NULL, error TEXT, records TEXT NOT NULL DEFAULT '[]',
                    auto_process INTEGER NOT NULL DEFAULT 0,
                    ocr_mode TEXT NOT NULL DEFAULT 'fast',
                    inserted_count INTEGER NOT NULL DEFAULT 0, skipped_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY, document_id TEXT, job_id TEXT NOT NULL,
                    action TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    before_json TEXT, after_json TEXT
                );
                PRAGMA user_version=1;
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
            for name in ("auto_process", "inserted_count", "skipped_count"):
                if name not in columns:
                    db.execute(f"ALTER TABLE jobs ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
            if "ocr_mode" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN ocr_mode TEXT NOT NULL DEFAULT 'fast'")
            initialize(db)
            db.execute("UPDATE jobs SET state='queued', error=NULL WHERE state='processing'")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def documents(self, include_lines=False):
        with self.connect() as db:
            result = []
            for row in db.execute("SELECT id, source, payload FROM documents ORDER BY date DESC, id"):
                record = json.loads(row["payload"])
                if not include_lines:
                    for key in ("lines", "warnings", "review_reasons", "locations", "source_pages"):
                        record.pop(key, None)
                result.append(dict(record, id=row["id"], source=row["source"]))
            return result

    def document(self, document_id):
        with self.connect() as db:
            row = db.execute("SELECT id, source, payload FROM documents WHERE id=?", (document_id,)).fetchone()
            return dict(json.loads(row["payload"]), id=row["id"], source=row["source"]) if row else None

    def matching_document(self, record):
        number = (record.get("number") or "").strip()
        transaction = (record.get("transaction_id") or "").strip()
        if not number and not transaction:
            return None
        identity = number or ("transaction:" + transaction)
        if record.get("kind") == "credit_memo":
            identity = "credit:" + identity + ":" + (transaction or record.get("date") or "")
        with self.connect() as db:
            row = db.execute("SELECT id, source, payload FROM documents WHERE kind=? AND number=?",
                             (record.get("kind"), identity)).fetchone()
            return dict(json.loads(row["payload"]), id=row["id"], source=row["source"]) if row else None

    def audit(self, document_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT action,created_at,before_json,after_json FROM audit_events WHERE document_id=? ORDER BY id",
                (document_id,))]

    def jobs(self):
        with self.connect() as db:
            rows = db.execute("""SELECT id,filename,source,state,error,auto_process,ocr_mode,inserted_count,skipped_count,
                CASE WHEN state='review' THEN COALESCE(json_extract(records,'$[0].warnings[0]'),
                    json_extract(records,'$[0].review_reasons[0]')) END AS review_reason,
                CASE WHEN state='review' THEN json_array_length(records) ELSE 0 END AS review_count
                FROM jobs ORDER BY rowid DESC""").fetchall()
            return [dict(r, records=[]) for r in rows]

    def job(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            return dict(row) if row else None

    def processing(self):
        with self.connect() as db:
            return bool(db.execute("SELECT 1 FROM jobs WHERE state IN ('queued','processing') LIMIT 1").fetchone())

    def job_update(self, job_id, state, records=None, error=None):
        with self.connect() as db:
            db.execute("UPDATE jobs SET state=?, records=?, error=? WHERE id=?",
                       (state, json.dumps(records or []), error, job_id))

    def approve(self, job_id, records):
        return self.save_records(job_id, records, [])

    def approve_selected(self, job_id, records, selected):
        job = self.job(job_id)
        if not job or job["state"] != "review":
            raise ValueError("This job is not awaiting review.")
        original = json.loads(job["records"])
        if len(records) != len(original) or not selected or any(
            type(i) is not int or i < 0 or i >= len(original) for i in selected
        ):
            raise ValueError("Invalid record selection.")
        indices = set(selected)
        for i in indices:
            if not isinstance(records[i].get("review_actor"), str) or not 0 < len(records[i]["review_actor"].strip()) <= 100 or not isinstance(
                records[i].get("review_note"), str) or not 0 < len(records[i]["review_note"].strip()) <= 500:
                raise ValueError("Enter an operator name and review reason.")
        return self.save_records(job_id, [r for i, r in enumerate(records) if i in indices],
                                 [r for i, r in enumerate(records) if i not in indices],
                                 originals=[r for i, r in enumerate(original) if i in indices])

    @staticmethod
    def gstin_checksum_valid(value):
        alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        if len(value) != 15 or any(c not in alphabet for c in value):
            return False
        factor, total = 2, 0
        for char in reversed(value[:-1]):
            product = alphabet.index(char) * factor
            total += product // 36 + product % 36
            factor = 3 - factor
        return alphabet[(36 - total % 36) % 36] == value[-1]

    @classmethod
    def posting_issues(cls, record):
        """Explain why a record cannot be posted without review."""
        issues = list(record.get("warnings") or [])
        if record.get("kind") != "invoice" or record.get("status") != "Paid":
            issues.append("Only paid invoices can post automatically.")
        if not re.fullmatch(r"[A-Z]{2,5}\d{2,4}-\d{6,12}", record.get("number") or ""):
            issues.append("Invoice ID is missing or invalid.")
        if not re.fullmatch(r"\d+", record.get("account_id") or "") or not record.get("account"):
            issues.append("Client identity is incomplete.")
        if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", record.get("gstin") or ""):
            issues.append("Customer GSTIN is missing or invalid.")
        elif not cls.gstin_checksum_valid(record["gstin"]):
            issues.append("Customer GSTIN checksum does not match.")
        if type(record.get("printed_total")) is not int:
            issues.append("Printed total was not found.")
        locations = record.get("locations") or {}
        if not all(locations.get(k) for k in ("number", "account_id", "gstin", "date_text", "subtotal", "printed_total")):
            issues.append("Critical fields could not all be located on the source page.")
        elif any(len(locations[k]) != 1 for k in ("number", "account_id", "gstin", "date_text", "subtotal", "printed_total")):
            issues.append("A critical value appears multiple times; confirm its source.")
        try:
            from datetime import datetime
            datetime.fromisoformat(record["date"])
        except (KeyError, TypeError, ValueError):
            issues.append("Document date is invalid.")
        amounts = [record.get(k) for k in ("subtotal", "tax", "total")]
        if any(type(v) is not int or v < 0 for v in amounts) or amounts[2] <= 0:
            return list(dict.fromkeys([*issues, "Financial amounts are incomplete or invalid."]))
        taxes = [record.get(k) for k in ("igst", "cgst", "sgst") if record.get(k) is not None]
        if not taxes or any(type(v) is not int or v < 0 for v in taxes) or sum(taxes) != amounts[1]:
            issues.append("Tax components do not reconcile.")
        if not all(locations.get(k) for k in ("igst", "cgst", "sgst") if record.get(k) is not None):
            issues.append("Tax components could not be located on the source page.")
        lines = record.get("lines") or []
        if not lines or any(type(line.get("amount")) is not int or line["amount"] < 0 for line in lines):
            issues.append("Campaign line amounts are incomplete.")
        elif abs(sum(line["amount"] for line in lines) - amounts[0]) > 1:
            issues.append("Campaign lines do not reconcile to subtotal.")
        if abs(amounts[0] + amounts[1] - amounts[2]) > 1:
            issues.append("Subtotal and tax do not reconcile to total.")
        if type(record.get("printed_total")) is int and abs(record["printed_total"] - amounts[2]) > 1:
            issues.append("Printed total differs from the extracted total.")
        return list(dict.fromkeys(issues))

    @classmethod
    def safe_to_save(cls, record):
        return not cls.posting_issues(record)

    @staticmethod
    def same_financial_record(old, new):
        fields = ("kind", "number", "account_id", "gstin", "date", "status", "subtotal",
                  "tax", "igst", "cgst", "sgst", "total", "lines")
        return all(old.get(field) == new.get(field) for field in fields)

    def auto_approve(self, job_id):
        job = self.job(job_id)
        if not job or job["state"] != "review":
            raise ValueError("This job is not awaiting processing.")
        records = json.loads(job["records"])
        with self.connect() as db:
            locked = {r[0] for r in db.execute("SELECT month FROM period_locks")}
        ready, remaining = [], []
        for record in records:
            record["review_reasons"] = [r for r in record.get("review_reasons", []) if not r.startswith("Accounting period ")]
            try:
                month = month_of(record.get("date"))
            except ValueError:
                month = None
            if month in locked:
                record.setdefault("review_reasons", []).append(f"Accounting period {month} is locked.")
            (ready if self.safe_to_save(record) and month not in locked else remaining).append(record)
        if not ready:
            self.job_update(job_id, "review", remaining)
            return {"inserted": 0, "skipped": 0, "remaining": len(remaining)}
        result = self.save_records(job_id, ready, remaining)
        return result

    def save_records(self, job_id, records, remaining, originals=None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job or job["state"] != "review":
                raise ValueError("This job is not awaiting review.")
            if not records:
                raise ValueError("Select at least one record.")
            import uuid
            inserted = skipped = conflicts = 0
            remaining = list(remaining)
            for index, record in enumerate(records):
                number = (record.get("number") or "").strip()
                transaction = (record.get("transaction_id") or "").strip()
                if not number and not transaction:
                    raise ValueError("Each record needs a tax invoice ID or transaction reference.")
                if type(record.get("total")) is not int or record["total"] <= 0:
                    raise ValueError("Each record needs a positive total.")
                if record.get("kind") not in ("invoice", "credit_memo"):
                    raise ValueError("Invalid document type.")
                require_open(db, record.get("date"))
                for field in ("subtotal", "tax", "total"):
                    value = record.get(field)
                    if type(value) is not int or value < 0:
                        raise ValueError("Subtotal, tax and total must be nonnegative integer paise.")
                if abs(record["subtotal"] + record["tax"] - record["total"]) > 1:
                    raise ValueError("Subtotal and tax must reconcile to total.")
                taxes = [record.get(k) for k in ("igst", "cgst", "sgst") if record.get(k) is not None]
                if taxes and (any(type(v) is not int or v < 0 for v in taxes) or sum(taxes) != record["tax"]):
                    raise ValueError("Tax components must reconcile to tax.")
                lines = record.get("lines") or []
                if lines and (any(type(line.get("amount")) is not int or line["amount"] < 0 for line in lines)
                              or abs(sum(line["amount"] for line in lines) - record["subtotal"]) > 1):
                    raise ValueError("Campaign lines must reconcile to subtotal.")
                # Keep the printed invoice ID nullable. A transaction reference is
                # an internal fallback, never a fabricated tax invoice number.
                identity = number or ("transaction:" + transaction)
                if record["kind"] == "credit_memo":
                    reference = transaction or record.get("date") or ""
                    identity = "credit:" + identity + ":" + reference
                existing = db.execute("SELECT payload FROM documents WHERE kind=? AND number=?",
                                      (record["kind"], identity)).fetchone()
                if existing:
                    if self.same_financial_record(json.loads(existing["payload"]), record):
                        skipped += 1
                    else:
                        conflicts += 1
                        warning = "This ID already exists with different financial data. Resolve the conflict before saving."
                        remaining.append(dict(record, warnings=list(dict.fromkeys([*(record.get("warnings") or []), warning]))))
                    continue
                document_id = str(uuid.uuid4())
                db.execute("""INSERT INTO documents
                        (id,kind,number,account,account_id,date,status,subtotal,tax,total,source,payload)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (document_id, record["kind"], identity, record.get("account"),
                         record.get("account_id"), record.get("date"), record.get("status"),
                         record.get("subtotal"), record.get("tax"), record["total"], job["source"],
                         json.dumps(record)))
                db.execute("""INSERT INTO audit_events(document_id,job_id,action,before_json,after_json)
                           VALUES (?,?,?,?,?)""",
                           (document_id, job_id, "reviewed" if originals is not None else "auto_posted",
                            json.dumps(originals[index]) if originals is not None else None, json.dumps(record)))
                inserted += 1
            db.execute("""UPDATE jobs SET state=?, records=?,
                       inserted_count=inserted_count+?, skipped_count=skipped_count+? WHERE id=?""",
                       ("review" if remaining else "approved", json.dumps(remaining), inserted, skipped, job_id))
            return {"inserted": inserted, "skipped": skipped, "conflicts": conflicts, "remaining": len(remaining)}

    def backup(self, destination):
        with self.connect() as db:
            target = sqlite3.connect(destination)
            try:
                db.backup(target)
            finally:
                target.close()

    def restore(self, archive_path):
        """Validate a backup before replacing the live database; preserve a safety copy."""
        with tempfile.TemporaryDirectory(dir=self.folder) as temp:
            staging = Path(temp)
            with zipfile.ZipFile(archive_path) as archive:
                entries = archive.infolist()
                if sum(e.file_size for e in entries) > 2 * 1024**3:
                    raise ValueError("Backup exceeds the 2 GB restore limit.")
                names = [e.filename for e in entries]
                if len(names) != len(set(names)) or "workspace.db" not in names:
                    raise ValueError("Invalid backup manifest.")
                for entry in entries:
                    if entry.filename != "workspace.db" and not re.fullmatch(r"sources/[0-9a-f-]{36}\.pdf", entry.filename):
                        raise ValueError("Unexpected backup entry.")
                    dest = staging / entry.filename
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as src, dest.open("wb") as out:
                        shutil.copyfileobj(src, out)
            source = sqlite3.connect(f"file:{(staging / 'workspace.db').as_posix()}?mode=ro", uri=True)
            try:
                if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Backup database is damaged.")
                if source.execute("PRAGMA user_version").fetchone()[0] != 1:
                    raise ValueError("Unsupported backup version.")
                tables = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {"documents", "jobs", "settings"}.issubset(tables):
                    raise ValueError("Backup does not contain a Fintrack workspace.")
                for (name,) in source.execute("SELECT source FROM documents UNION SELECT source FROM jobs"):
                    if not name or not re.fullmatch(r"[0-9a-f-]{36}\.pdf", name) or not (staging / "sources" / name).is_file():
                        raise ValueError("Backup is missing a source PDF.")
                for pdf in (staging / "sources").glob("*.pdf"):
                    existing = self.files / pdf.name
                    if existing.exists():
                        import filecmp
                        if not filecmp.cmp(pdf, existing, shallow=False):
                            raise ValueError("A source file conflicts with the current workspace.")
                import uuid
                safety = self.folder / ("before-restore-" + str(uuid.uuid4()) + ".db")
                self.backup(safety)
                for pdf in (staging / "sources").glob("*.pdf"):
                    if not (self.files / pdf.name).exists():
                        shutil.copy2(pdf, self.files / pdf.name)
                with self.connect() as target:
                    source.backup(target)
                with self.connect() as db:
                    initialize(db)
                    db.execute("""CREATE TABLE IF NOT EXISTS audit_events (
                        id INTEGER PRIMARY KEY, document_id TEXT, job_id TEXT NOT NULL,
                        action TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                        before_json TEXT, after_json TEXT)""")
                    columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
                    for name in ("auto_process", "inserted_count", "skipped_count"):
                        if name not in columns:
                            db.execute(f"ALTER TABLE jobs ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
                    if "ocr_mode" not in columns:
                        db.execute("ALTER TABLE jobs ADD COLUMN ocr_mode TEXT NOT NULL DEFAULT 'fast'")
                    db.execute("UPDATE jobs SET state='queued', error=NULL WHERE state='processing'")
                return str(safety)
            finally:
                source.close()
