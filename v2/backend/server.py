import argparse
import hmac
import hashlib
import io
import json
import multiprocessing
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import date, datetime
from contextlib import closing
from concurrent.futures import CancelledError
from functools import wraps
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse, Response
from starlette.background import BackgroundTask
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from parser import parse
from store import Store
from finance import Finance

MAX_BYTES = 25 * 1024 * 1024


def lower_worker_priority():
    try:
        if os.name == "nt":
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x00004000)
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


def make_app(folder, token):
    store = Store(folder)
    finance = Finance(store)
    write_lock = threading.RLock()
    pool = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"), initializer=lower_worker_priority)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    stop = threading.Event()
    backup_status = {"error": None}
    app.add_middleware(CORSMiddleware, allow_origins=[
        "http://127.0.0.1:1420", "http://localhost:1420", "http://tauri.localhost",
        "https://tauri.localhost", "tauri://localhost"],
        allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])

    def auth(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization, "Bearer " + token):
            raise HTTPException(401, "Unauthorized")

    def serialized(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with write_lock:
                return fn(*args, **kwargs)
        return wrapped

    def complete(job_id, future):
        try:
            records = future.result()
            for record in records:
                record["review_reasons"] = store.posting_issues(record)
        except CancelledError:
            store.job_update(job_id, "queued")
            return
        except Exception as exc:
            store.job_update(job_id, "error", error=str(exc)[:300])
            return
        with write_lock:
            store.job_update(job_id, "review", records)
            job = store.job(job_id)
            if job and job["auto_process"]:
                try:
                    store.auto_approve(job_id)
                except (ValueError, sqlite3.Error):
                    # Keep the extracted records available for manual review.
                    pass

    def queue_job(job):
        source = store.files / job["source"]
        if not source.is_file():
            store.job_update(job["id"], "error", error="Source PDF is missing.")
            return
        store.job_update(job["id"], "processing")
        try:
            future = pool.submit(parse, str(source), job.get("ocr_mode", "fast"))
            future.add_done_callback(lambda f: complete(job["id"], f))
        except RuntimeError as exc:
            store.job_update(job["id"], "error", error=str(exc)[:300])

    def resume():
        for job in store.jobs():
            if job["state"] == "queued":
                queue_job(job)

    def automatic_backup():
        folder = store.folder / "auto-backups"
        while not stop.is_set():
            try:
                folder.mkdir(exist_ok=True)
                existing = sorted(folder.glob("fintrack-*.zip"))
                if existing and time.time() - existing[-1].stat().st_mtime < 24 * 3600:
                    stop.wait(3600)
                    continue
                with store.connect() as db:
                    has_data = db.execute("SELECT EXISTS(SELECT 1 FROM jobs) OR EXISTS(SELECT 1 FROM documents) "
                                          "OR EXISTS(SELECT 1 FROM finance_events)").fetchone()[0]
                if not has_data:
                    stop.wait(3600)
                    continue
                with tempfile.TemporaryDirectory(dir=folder) as tmp:
                    snapshot = Path(tmp) / "workspace.db"
                    store.backup(snapshot)
                    with snapshot.open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    markers = sorted(folder.glob("fintrack-*.sha256"))
                    previous = markers[-1] if markers else None
                    if not previous or previous.read_text().strip() != digest or not previous.with_suffix(".zip").exists():
                        target = folder / ("fintrack-" + datetime.now().strftime("%Y-%m-%d-%H%M%S") + ".zip")
                        archive_path = Path(tmp) / "backup.zip"
                        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                            archive.write(snapshot, "workspace.db")
                            with closing(sqlite3.connect(snapshot)) as db:
                                sources = [r[0] for r in db.execute("SELECT source FROM jobs UNION SELECT source FROM documents")]
                            for source in sources:
                                if not source or Path(source).name != source:
                                    raise ValueError("Invalid source reference in backup.")
                                archive.write(store.files / source, "sources/" + source)
                        os.replace(archive_path, target)
                        target.with_suffix(".sha256").write_text(digest, encoding="ascii")
                backup_status["error"] = None
            except Exception as exc:
                backup_status["error"] = str(exc)[:300]
            stop.wait(3600)

    @app.on_event("startup")
    def startup():
        resume()
        threading.Thread(target=automatic_backup, daemon=True).start()

    @app.on_event("shutdown")
    def shutdown():
        stop.set()
        pool.shutdown(wait=False, cancel_futures=True)

    def finance_call(fn, *args):
        try:
            return fn(*args)
        except (ValueError, TypeError, KeyError, sqlite3.Error) as exc:
            raise HTTPException(400, str(exc))

    @app.get("/accounting", dependencies=[Depends(auth)])
    def accounting():
        return finance.overview()

    @app.post("/accounting/period", dependencies=[Depends(auth)])
    @serialized
    def period(body: dict):
        if type(body.get("locked")) is not bool:
            raise HTTPException(400, "Choose lock or unlock.")
        return finance_call(finance.period, body.get("month"), body["locked"], body.get("actor"), body.get("reason"))

    @app.post("/accounting/credit", dependencies=[Depends(auth)])
    @serialized
    def credit(body: dict):
        return finance_call(finance.link_credit, body.get("credit_id"), body.get("invoice_id"), body.get("actor"), body.get("reason"))

    @app.post("/accounting/payment", dependencies=[Depends(auth)])
    @serialized
    def payment(body: dict):
        return finance_call(finance.match_payment, body.get("bank_id"), body.get("invoice_id"), body.get("amount"),
                            body.get("actor"), body.get("reason"))

    @app.post("/accounting/gst-match", dependencies=[Depends(auth)])
    @serialized
    def gst_match(body: dict):
        return finance_call(finance.match_gst, body.get("entry_id"), body.get("invoice_id"), body.get("actor"), body.get("reason"))

    @app.post("/accounting/reverse", dependencies=[Depends(auth)])
    @serialized
    def reverse(body: dict):
        return finance_call(finance.reverse, body.get("kind"), body.get("first"), body.get("second"),
                            body.get("actor"), body.get("reason"))

    @app.post("/accounting/quality", dependencies=[Depends(auth)])
    @serialized
    def quality(body: dict):
        return finance_call(finance.label, body.get("document_id"), body.get("expected"),
                            body.get("actor"), body.get("reason"))

    @app.post("/accounting/import/{kind}", dependencies=[Depends(auth)])
    @serialized
    def accounting_import(kind: str, file: UploadFile = File(...), actor: str = "", reason: str = ""):
        try:
            data = file.file.read(5 * 1024 * 1024 + 1)
            if len(data) > 5 * 1024 * 1024:
                raise ValueError("CSV exceeds 5 MB.")
            return finance_call(finance.import_csv, kind, data.decode("utf-8-sig"), actor, reason)
        except (ValueError, UnicodeError) as exc:
            raise HTTPException(400, str(exc))
        finally:
            file.file.close()

    @app.get("/backup-status", dependencies=[Depends(auth)])
    def backup_status_view():
        files = sorted((store.folder / "auto-backups").glob("fintrack-*.zip"))
        return {"latest": str(files[-1]) if files else None, "error": backup_status["error"],
                "folder": str(store.folder / "auto-backups")}

    @app.get("/health", dependencies=[Depends(auth)])
    def health():
        return {"ready": True, "data": str(store.folder)}

    @app.post("/documents/match", dependencies=[Depends(auth)])
    def match_document(record: dict):
        return store.matching_document(record)

    @app.get("/documents", dependencies=[Depends(auth)])
    def documents():
        return store.documents()

    @app.get("/documents/{document_id}", dependencies=[Depends(auth)])
    def document(document_id: str):
        result = store.document(document_id)
        if not result:
            raise HTTPException(404, "Document not found.")
        return result

    @app.get("/documents/{document_id}/audit", dependencies=[Depends(auth)])
    def document_audit(document_id: str):
        if not store.document(document_id):
            raise HTTPException(404, "Document not found.")
        return store.audit(document_id)

    @app.get("/jobs", dependencies=[Depends(auth)])
    def jobs():
        return store.jobs()

    @app.get("/jobs/{job_id}", dependencies=[Depends(auth)])
    def job_detail(job_id: str):
        job = store.job(job_id)
        if not job:
            raise HTTPException(404, "Import not found.")
        return dict(job, records=json.loads(job["records"]))

    @app.post("/import", dependencies=[Depends(auth)])
    @serialized
    def upload(files: list[UploadFile] = File(...), auto: bool = False, ocr_mode: str = "fast"):
        if ocr_mode not in ("fast", "enhanced"):
            raise HTTPException(400, "Invalid OCR mode.")
        if len(files) > 100:
            raise HTTPException(400, "Upload at most 100 PDFs per batch.")
        result = []
        for file in files:
            job_id = str(uuid.uuid4())
            source = job_id + ".pdf"
            path = store.files / source
            try:
                with path.open("wb") as out:
                    size = 0
                    while chunk := file.file.read(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise ValueError("File exceeds 25 MB.")
                        out.write(chunk)
                with path.open("rb") as inp:
                    if inp.read(5) != b"%PDF-":
                        raise ValueError("Not a PDF file.")
                with store.connect() as db:
                    db.execute("INSERT INTO jobs(id,filename,source,state,auto_process,ocr_mode) VALUES (?,?,?,'queued',?,?)",
                               (job_id, Path(file.filename or "invoice.pdf").name, source, int(auto), ocr_mode))
                store.job_update(job_id, "processing")
                try:
                    future = pool.submit(parse, str(path), ocr_mode)
                    future.add_done_callback(lambda f, jid=job_id: complete(jid, f))
                    result.append({"id": job_id, "filename": file.filename, "state": "queued"})
                except RuntimeError as exc:
                    store.job_update(job_id, "error", error=str(exc)[:300])
                    result.append({"id": job_id, "filename": file.filename, "state": "error", "error": "Worker unavailable."})
            except (ValueError, OSError) as exc:
                path.unlink(missing_ok=True)
                result.append({"filename": file.filename, "state": "error", "error": str(exc)})
            finally:
                file.file.close()
        return result

    @app.post("/jobs/{job_id}/approve", dependencies=[Depends(auth)])
    @serialized
    def approve(job_id: str, selection: dict):
        try:
            return store.approve_selected(job_id, selection["records"], selection["selected"])
        except (ValueError, TypeError, KeyError) as exc:
            raise HTTPException(400, str(exc))

    @app.post("/jobs/process", dependencies=[Depends(auth)])
    @serialized
    def process_selected(job_ids: list[str]):
        results = []
        for job_id in dict.fromkeys(job_ids):
            try:
                results.append(dict(store.auto_approve(job_id), id=job_id))
            except (ValueError, sqlite3.Error) as exc:
                results.append({"id": job_id, "error": str(exc)})
        return results

    @app.post("/jobs/{job_id}/retry", dependencies=[Depends(auth)])
    @serialized
    def retry(job_id: str):
        job = store.job(job_id)
        if not job or job["state"] != "error":
            raise HTTPException(409, "Only failed imports can be retried.")
        path = store.files / job["source"]
        if not path.is_file():
            raise HTTPException(404, "Source PDF is missing.")
        store.job_update(job_id, "processing")
        try:
            future = pool.submit(parse, str(path), job.get("ocr_mode", "fast"))
            future.add_done_callback(lambda f: complete(job_id, f))
        except Exception as exc:
            store.job_update(job_id, "error", error=str(exc)[:300])
            raise HTTPException(500, "Worker unavailable.")
        return {"state": "processing"}

    @app.get("/source/{source}", dependencies=[Depends(auth)])
    def source_file(source: str):
        if not __import__("re").fullmatch(r"[0-9a-f-]{36}\.pdf", source):
            raise HTTPException(404)
        path = store.files / source
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="application/pdf")

    @app.get("/source/{source}/page/{page_number}", dependencies=[Depends(auth)])
    def source_page(source: str, page_number: int):
        import re
        import pdfplumber
        if not re.fullmatch(r"[0-9a-f-]{36}\.pdf", source):
            raise HTTPException(404)
        path = store.files / source
        if not path.is_file():
            raise HTTPException(404)
        try:
            with pdfplumber.open(path) as pdf:
                if not 1 <= page_number <= len(pdf.pages):
                    raise HTTPException(404)
                page = pdf.pages[page_number - 1]
                image = page.to_image(resolution=min(120, 1600 * 72 / max(page.width, page.height))).original
                data = io.BytesIO()
                image.save(data, format="PNG")
                return Response(data.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, "Could not render this PDF page.")

    def make_export(start=None, end=None, kind="all", selected_ids=None):
        if kind not in ("all", "invoice", "credit_memo") or (start and end and start > end):
            raise HTTPException(400, "Invalid report filters.")
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoices"
        keys = ["number", "kind", "account", "account_id", "gstin", "pan", "supply", "state_code", "date",
                "transaction_id", "payment_method", "status", "biller_gstin", "biller_pan", "product_type",
                "hsn_sac", "campaign", "impressions", "subtotal", "igst", "cgst", "sgst", "tax", "total"]
        ws.append(["Invoice ID", "Type", "Account", "Account ID", "Customer GSTIN", "Customer PAN",
                   "Place of supply", "State code", "Date", "Transaction ID", "Payment method", "Status",
                   "Biller GSTIN", "Biller PAN", "Product type", "HSN/SAC", "First campaign", "Impressions",
                   "Subtotal INR", "IGST INR", "CGST INR", "SGST INR", "Tax INR", "Total INR"])
        for cell in ws[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="164E63")
        lines = wb.create_sheet("Campaign lines")
        lines.append(["Invoice ID", "Transaction reference", "Type", "Line", "Campaign", "Ad set",
                      "From", "To", "Impressions", "Amount INR"])
        for cell in lines[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="164E63")

        def safe(value):
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + value
            return value

        for record in store.documents(include_lines=True):
            if selected_ids is not None and record.get("id") not in selected_ids:
                continue
            day = (record.get("date") or "")[:10]
            if (kind != "all" and record["kind"] != kind) or (start and day < start.isoformat()) or (end and day > end.isoformat()):
                continue
            values = []
            for key in keys:
                value = record.get(key)
                if key in ("subtotal", "igst", "cgst", "sgst", "tax", "total") and isinstance(value, int):
                    value = value / 100 * (-1 if record["kind"] == "credit_memo" else 1)
                values.append(safe(value))
            ws.append(values)
            for item in record.get("lines", []):
                amount = item.get("amount")
                if isinstance(amount, int):
                    amount = amount / 100 * (-1 if record["kind"] == "credit_memo" else 1)
                lines.append([safe(v) for v in [
                    record.get("number"), record.get("transaction_id"), record["kind"], item.get("line_number"),
                    item.get("campaign"), item.get("ad_set"), item.get("date_from"), item.get("date_to"),
                    item.get("impressions"), amount]])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        lines.freeze_panes = "A2"
        lines.auto_filter.ref = lines.dimensions
        from openpyxl.utils import get_column_letter
        for sheet in (ws, lines):
            for index in range(1, sheet.max_column + 1):
                sheet.column_dimensions[get_column_letter(index)].width = 22
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.get("/export", dependencies=[Depends(auth)])
    def export(start: date | None = None, end: date | None = None, kind: str = "all"):
        return make_export(start, end, kind)

    @app.post("/export/selection", dependencies=[Depends(auth)])
    def export_selection(ids: list[str]):
        if not ids or len(ids) > 10000:
            raise HTTPException(400, "Select between 1 and 10,000 documents.")
        return make_export(selected_ids=set(ids))

    @app.get("/backup", dependencies=[Depends(auth)])
    @serialized
    def backup():
        folder = Path(tempfile.mkdtemp(prefix="fintrack-backup-"))
        try:
            db_copy = folder / "workspace.db"
            store.backup(db_copy)
            archive = folder / "workspace.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
                output.write(db_copy, "workspace.db")
                for source in store.files.glob("*.pdf"):
                    output.write(source, "sources/" + source.name)
            return FileResponse(archive, media_type="application/zip", background=BackgroundTask(shutil.rmtree, folder))
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    @app.post("/restore", dependencies=[Depends(auth)])
    @serialized
    def restore(file: UploadFile = File(...)):
        if store.processing():
            raise HTTPException(409, "Wait for processing to finish before restoring.")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "backup.zip"
            try:
                with path.open("wb") as out:
                    size = 0
                    while chunk := file.file.read(1024 * 1024):
                        size += len(chunk)
                        if size > 2 * 1024**3:
                            raise ValueError("Backup exceeds the 2 GB limit.")
                        out.write(chunk)
                safety = store.restore(path)
                resume()
                return {"safety_backup": safety}
            except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
                raise HTTPException(400, str(exc))
            finally:
                file.file.close()

    return app


if __name__ == "__main__":
    multiprocessing.freeze_support()
    args = argparse.ArgumentParser()
    args.add_argument("--port", type=int, required=True)
    args.add_argument("--data", required=True)
    options = args.parse_args()
    token = os.environ.get("FINTRACK_TOKEN")
    if not token:
        raise SystemExit("FINTRACK_TOKEN is required")
    import uvicorn
    uvicorn.run(make_app(options.data, token), host="127.0.0.1", port=options.port, access_log=False)
