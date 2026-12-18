"""ui/screens/import_screen.py — Screen 4: PDF import with preview."""
import logging
import os
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from tkinter import filedialog, messagebox

import customtkinter as ctk

from config import COLOUR
from core.parser import InvoiceParser

logger = logging.getLogger(__name__)


def _parse_pdf_file(path: str) -> tuple[str, list[dict] | None, str | None]:
    """
    Module-level so it can be pickled and sent to a ProcessPoolExecutor
    worker (a bound method or a closure cannot be pickled). Parses one PDF
    and returns (path, records, error) instead of raising, so a failure
    surfaces in the result tuple rather than crashing the worker process.
    """
    try:
        return path, InvoiceParser.parse(path), None
    except ValueError as e:
        return path, None, str(e)


class ImportScreen(ctk.CTkFrame):
    """Lets the CA pick PDF invoices, preview parsed data, then save to the DB."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db

        self._selected_files: list[str] = []
        self._parsed_records: list[dict] = []
        self._file_status: dict[str, str] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        header = ctk.CTkLabel(body, text="Import PDFs", font=ctk.CTkFont(size=20, weight="bold"),
                               text_color=COLOUR["text_dark"])
        header.grid(row=0, column=0, sticky="w", padx=20, pady=(20, 10))

        self._drop_zone = ctk.CTkFrame(body, fg_color=COLOUR["card_bg"], corner_radius=10,
                                        border_width=2, border_color=COLOUR["accent"], height=120)
        self._drop_zone.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        self._drop_label = ctk.CTkLabel(
            self._drop_zone, text="Drag & drop PDF invoices here, or click to browse",
            font=ctk.CTkFont(size=13), text_color=COLOUR["text_mid"],
        )
        self._drop_label.place(relx=0.5, rely=0.5, anchor="center")
        self._drop_zone.bind("<Button-1>", lambda e: self._browse_files())
        self._drop_label.bind("<Button-1>", lambda e: self._browse_files())

        self._file_list_box = ctk.CTkTextbox(body, height=100, fg_color=COLOUR["card_bg"])
        self._file_list_box.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        self._file_list_box.configure(state="disabled")

        preview_label = ctk.CTkLabel(body, text="Preview", font=ctk.CTkFont(size=13, weight="bold"),
                                      text_color=COLOUR["text_dark"])
        preview_label.grid(row=3, column=0, sticky="w", padx=20)

        from ui.components.data_table import DataTable
        self._preview_table = DataTable(
            body,
            columns=["Tax Invoice ID", "Client", "Date", "Total", "Status", "Doc Type"],
            col_widths={"Tax Invoice ID": 160, "Client": 240, "Date": 170,
                        "Total": 110, "Status": 100, "Doc Type": 100},
            height=8,
        )
        self._preview_table.grid(row=4, column=0, sticky="ew", padx=20, pady=(4, 10))

        action_bar = ctk.CTkFrame(body, fg_color="transparent")
        action_bar.grid(row=5, column=0, sticky="w", padx=20, pady=(0, 10))
        self._parse_btn = ctk.CTkButton(action_bar, text="Parse Selected Files",
                                         command=self._start_parse, fg_color=COLOUR["accent"],
                                         hover_color=COLOUR["accent_hover"])
        self._parse_btn.pack(side="left", padx=(0, 8))
        self._save_btn = ctk.CTkButton(action_bar, text="Confirm & Save to DB",
                                        command=self._save_to_db, fg_color=COLOUR["success"],
                                        state="disabled")
        self._save_btn.pack(side="left", padx=(0, 8))
        clear_btn = ctk.CTkButton(action_bar, text="Clear", command=self._clear, fg_color=COLOUR["text_mid"])
        clear_btn.pack(side="left")

        self._progress = ctk.CTkProgressBar(body, mode="determinate", progress_color=COLOUR["success"])
        self._progress.grid(row=6, column=0, sticky="ew", padx=20, pady=(0, 4))
        self._progress.set(0)
        self._status_label = ctk.CTkLabel(body, text="", text_color=COLOUR["text_mid"])
        self._status_label.grid(row=7, column=0, sticky="w", padx=20, pady=(0, 10))

        log_label = ctk.CTkLabel(body, text="Recent imports", font=ctk.CTkFont(size=13, weight="bold"),
                                  text_color=COLOUR["text_dark"])
        log_label.grid(row=8, column=0, sticky="w", padx=20)
        self._log_table = DataTable(
            body, columns=["File", "Date", "Inserted", "Skipped", "Status"],
            col_widths={"File": 280, "Date": 170, "Inserted": 80, "Skipped": 80, "Status": 100},
            height=6,
        )
        self._log_table.grid(row=9, column=0, sticky="ew", padx=20, pady=(4, 20))

    def refresh(self) -> None:
        """Reload the recent import log table."""
        self._log_table.clear()
        for row in self.db.fetch_import_log(limit=20):
            self._log_table.insert_row([
                row["file_name"], row["imported_at"], row["records_inserted"],
                row["records_skipped"], row["status"],
            ])

    def _browse_files(self) -> None:
        paths = filedialog.askopenfilenames(filetypes=[("PDF", "*.pdf")])
        if not paths:
            return
        self._selected_files = list(paths)
        self._file_status = {p: "Pending" for p in paths}
        self._render_file_list()

    def _render_file_list(self) -> None:
        self._file_list_box.configure(state="normal")
        self._file_list_box.delete("1.0", "end")
        icons = {"Pending": "○", "Imported": "✓", "Skipped": "⊘", "Error": "✗"}
        for path in self._selected_files:
            status = self._file_status.get(path, "Pending")
            self._file_list_box.insert("end", f"{icons.get(status, '○')}  {os.path.basename(path)}  ({status})\n")
        self._file_list_box.configure(state="disabled")

    def _start_parse(self) -> None:
        if not self._selected_files:
            messagebox.showinfo("No files", "Please select PDF files first.")
            return
        self._parse_btn.configure(state="disabled")
        self._save_btn.configure(state="disabled")
        self._progress.set(0)
        total = len(self._selected_files)
        self._status_label.configure(text=f"Parsing 0 of {total} files (0%)")
        thread = threading.Thread(target=self._parse_worker, daemon=True)
        thread.start()

    def _parse_worker(self) -> None:
        records: list[dict] = []
        errors: list[str] = []
        total = len(self._selected_files)
        done_count = 0
        # Lock protects self._file_status, records/errors, and done_count
        # from concurrent writes if this code is later extended to mutate
        # shared state directly from a callback running on another thread.
        lock = threading.Lock()

        # ProcessPoolExecutor (not ThreadPoolExecutor) for real parallelism:
        # InvoiceParser.parse() is CPU-bound pure-Python regex work, which
        # the GIL serializes across threads — measured speedup with threads
        # was ~1.0x. Separate processes each have their own GIL, so this
        # actually parallelizes across CPU cores. _parse_pdf_file is a
        # module-level function because process pools can only pickle
        # top-level functions, not bound methods or closures.
        with ProcessPoolExecutor(max_workers=4) as executor:
            future_to_path = {
                executor.submit(_parse_pdf_file, path): path
                for path in self._selected_files
            }
            for future in as_completed(future_to_path):
                path, parsed, error = future.result()
                with lock:
                    if error:
                        logger.error("Parse error for %s: %s", path, error)
                        errors.append(error)
                        self._file_status[path] = "Error"
                    else:
                        records.extend(parsed)
                        self._file_status[path] = "Imported" if parsed else "Skipped"
                    done_count += 1
                    current = done_count
                self.after(0, lambda d=current, t=total: self._update_progress(d, t))

        self.after(0, lambda: self._on_parse_done(records, errors))

    def _update_progress(self, done: int, total: int) -> None:
        """Advance the progress bar and status label as each PDF finishes parsing."""
        fraction = done / total if total else 0.0
        self._progress.set(fraction)
        self._status_label.configure(text=f"Parsing {done} of {total} files ({fraction * 100:.0f}%)")
        if done % 10 == 0 or done == total:
            self._render_file_list()

    def _on_parse_done(self, records: list[dict], errors: list[str]) -> None:
        self._parsed_records = records
        self._parse_btn.configure(state="normal")
        self._render_file_list()

        self._preview_table.clear()
        for record in records[:100]:
            self._preview_table.insert_row([
                record.get("tax_invoice_id", "Not Found"),
                record.get("account_name", "Not Found"),
                record.get("document_date", "Not Found"),
                record.get("total_paid_amount") or "",
                record.get("payment_status", ""),
                record.get("document_type", ""),
            ])

        if records:
            self._save_btn.configure(state="normal")
        status_text = f"Parsed {len(records)} record(s) from {len(self._selected_files)} file(s)."
        if len(records) > 100:
            status_text += " Showing first 100 in preview."
        if errors:
            status_text += f" {len(errors)} error(s)."
        self._status_label.configure(text=status_text)

    def _save_to_db(self) -> None:
        self._save_btn.configure(state="disabled")
        inserted = skipped = 0
        for record in self._parsed_records:
            ok, reason = self.db.insert_invoice(record)
            if ok:
                inserted += 1
            else:
                skipped += 1
                logger.info("Skipped invoice %s: %s", record.get("tax_invoice_id"), reason)

        self.db.log_import(
            file_name=", ".join(os.path.basename(p) for p in self._selected_files),
            inserted=inserted, skipped=skipped, status="success",
        )
        messagebox.showinfo("Import complete", f"{inserted} imported, {skipped} skipped.")
        self.refresh()
        self.app.notify_data_changed()
        self._clear()

    def _clear(self) -> None:
        self._selected_files = []
        self._parsed_records = []
        self._file_status = {}
        self._render_file_list()
        self._preview_table.clear()
        self._save_btn.configure(state="disabled")
        self._status_label.configure(text="")
        self._progress.set(0)
