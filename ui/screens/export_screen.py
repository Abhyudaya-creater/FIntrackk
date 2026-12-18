"""ui/screens/export_screen.py — Screen 5: filter + export to xlsx."""
import datetime
import logging
import os
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk

from config import COLOUR, EXPORTS_DIR, NA_PLACEHOLDER
from core.exporter import ExcelExporter
from ui.components.data_table import DataTable
from ui.components.wrap_frame import WrapFrame

logger = logging.getLogger(__name__)

_COMPANY_LABEL_MAX_CHARS = 26


def _truncate_label(text: str, max_chars: int = _COMPANY_LABEL_MAX_CHARS) -> str:
    """Shorten a long dropdown label to max_chars, ending in an ellipsis."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


class ExportScreen(ctk.CTkFrame):
    """Filter invoices and export them to a formatted Excel workbook."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db
        self._matching_rows: list = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(body, text="Export to Excel", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=COLOUR["text_dark"]).grid(row=0, column=0, sticky="w", padx=20, pady=(20, 10))

        filter_panel = WrapFrame(body, fg_color=COLOUR["card_bg"], corner_radius=8)
        filter_panel.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

        self._month_from_var = ctk.StringVar(value="All")
        self._month_to_var = ctk.StringVar(value="All")
        self._year_var = ctk.StringVar(value="All")
        self._company_var = ctk.StringVar(value="All")
        self._status_var = ctk.StringVar(value="All")
        self._company_label_to_name: dict[str, str] = {"All": "All"}

        # Fixed widths + dynamic_resizing=False stop a long selected value
        # (e.g. a long company name) from growing the widget past its cap
        # and shoving the rest of the filter bar off-screen. Each dropdown is
        # built inside its own "chip" frame (with its label) so WrapFrame can
        # wrap label+dropdown pairs together as a single unit.
        for label_text, attr_name, var, width in (
            ("Month from:", "_month_from_menu", self._month_from_var, 110),
            ("Month to:", "_month_to_menu", self._month_to_var, 110),
            ("Year:", "_year_menu", self._year_var, 90),
            ("Company:", "_company_menu", self._company_var, 200),
            ("Status:", "_status_menu", self._status_var, 110),
        ):
            chip = ctk.CTkFrame(filter_panel, fg_color="transparent")
            ctk.CTkLabel(chip, text=label_text, text_color=COLOUR["text_mid"]).pack(side="left", padx=(0, 2))
            menu = ctk.CTkOptionMenu(chip, variable=var, values=["All"], width=width, dynamic_resizing=False,
                                      command=lambda _: self._update_preview())
            menu.pack(side="left")
            setattr(self, attr_name, menu)
            filter_panel.add(chip)

        options_panel = ctk.CTkFrame(body, fg_color=COLOUR["card_bg"], corner_radius=8)
        options_panel.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))

        self._by_month_var = ctk.BooleanVar(value=True)
        self._igst_summary_var = ctk.BooleanVar(value=True)
        self._all_invoices_var = ctk.BooleanVar(value=True)

        ctk.CTkCheckBox(options_panel, text="Separate sheet per month",
                         variable=self._by_month_var).pack(side="left", padx=10, pady=10)
        ctk.CTkCheckBox(options_panel, text="Include IGST Summary sheet",
                         variable=self._igst_summary_var).pack(side="left", padx=10, pady=10)
        ctk.CTkCheckBox(options_panel, text="Include 'All Invoices' sheet",
                         variable=self._all_invoices_var).pack(side="left", padx=10, pady=10)

        self._firm_name_var = ctk.StringVar(value=self.db.get_setting("ca_firm_name", ""))
        ctk.CTkLabel(options_panel, text="CA Firm Name:").pack(side="left", padx=(20, 4))
        ctk.CTkEntry(options_panel, textvariable=self._firm_name_var, width=200).pack(side="left", padx=4)

        self._preview_label = ctk.CTkLabel(body, text="", text_color=COLOUR["text_mid"])
        self._preview_label.grid(row=3, column=0, sticky="w", padx=20, pady=(0, 4))

        self._preview_table = DataTable(
            body, columns=["Tax Invoice ID", "Client", "Date", "Total", "Status"],
            col_widths={"Tax Invoice ID": 160, "Client": 260, "Date": 170, "Total": 110, "Status": 100},
            height=10,
        )
        self._preview_table.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 10))

        self._export_btn = ctk.CTkButton(body, text="⬇  Export Excel", height=44,
                                          font=ctk.CTkFont(size=14, weight="bold"),
                                          fg_color=COLOUR["accent"], hover_color=COLOUR["accent_hover"],
                                          command=self._start_export)
        self._export_btn.grid(row=5, column=0, sticky="w", padx=20, pady=(0, 20))

    def refresh(self) -> None:
        """Repopulate filter dropdowns and the live preview."""
        months = ["All"] + self.db.distinct_values("month_name")
        years = ["All"] + [str(y) for y in self.db.distinct_values("year")]
        statuses = ["All"] + self.db.distinct_values("payment_status")

        # Long company names are truncated with an ellipsis for display only;
        # the full name is recovered from this map before querying the DB.
        company_names = self.db.distinct_values("account_name")
        self._company_label_to_name = {"All": "All"}
        company_labels = ["All"]
        seen_labels = {"All"}
        for name in company_names:
            label = _truncate_label(name)
            if label in seen_labels:
                label = name  # rare truncation collision: fall back to full name
            seen_labels.add(label)
            self._company_label_to_name[label] = name
            company_labels.append(label)

        self._month_from_menu.configure(values=months)
        self._month_to_menu.configure(values=months)
        self._year_menu.configure(values=years)
        self._company_menu.configure(values=company_labels)
        self._status_menu.configure(values=statuses)
        self._update_preview()

    def _update_preview(self) -> None:
        company_label = self._company_var.get()
        company = None if company_label == "All" else self._company_label_to_name.get(company_label, company_label)
        status = None if self._status_var.get() == "All" else self._status_var.get()
        year = None if self._year_var.get() == "All" else int(self._year_var.get())

        rows = self.db.fetch_invoices(year=year, company=company, status=status)

        month_from = self._month_from_var.get()
        month_to = self._month_to_var.get()
        if month_from != "All" or month_to != "All":
            from core.parser import InvoiceParser  # noqa: F401  (month ordering only)
            order = ["January", "February", "March", "April", "May", "June", "July",
                     "August", "September", "October", "November", "December"]
            lo = order.index(month_from) if month_from in order else 0
            hi = order.index(month_to) if month_to in order else 11
            rows = [r for r in rows if r["month_name"] in order and lo <= order.index(r["month_name"]) <= hi]

        self._matching_rows = rows
        subtotal = sum((r["subtotal_amount"] or 0) for r in rows)
        igst = sum((r["igst_amount"] or 0) for r in rows)
        total = sum((r["total_paid_amount"] or 0) for r in rows)
        self._preview_label.configure(
            text=f"{len(rows)} invoices match filters | Subtotal: ₹{subtotal:,.2f} | "
                 f"IGST: ₹{igst:,.2f} | Total: ₹{total:,.2f}"
        )
        self._preview_table.clear()
        for row in rows[:100]:
            self._preview_table.insert_row([
                row["tax_invoice_id"], row["account_name"] or NA_PLACEHOLDER,
                row["document_date"] or NA_PLACEHOLDER,
                f"₹{(row['total_paid_amount'] or 0):,.2f}", row["payment_status"],
            ])

    def _start_export(self) -> None:
        if not self._matching_rows:
            messagebox.showinfo("No data", "No invoices match the current filters.")
            return
        default_name = f"Meta_Invoices_{datetime.datetime.now():%Y%m%d_%H%M%S}.xlsx"
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx", initialfile=default_name,
            initialdir=EXPORTS_DIR, filetypes=[("Excel", "*.xlsx")],
        )
        if not path:
            return
        self._export_btn.configure(state="disabled", text="Exporting...")
        firm_name = self._firm_name_var.get()
        self.db.set_setting("ca_firm_name", firm_name)
        thread = threading.Thread(target=self._export_worker, args=(path, firm_name), daemon=True)
        thread.start()

    def _export_worker(self, path: str, firm_name: str) -> None:
        try:
            ExcelExporter.export(
                self._matching_rows, path,
                by_month=self._by_month_var.get(),
                include_igst_summary=self._igst_summary_var.get(),
                ca_firm_name=firm_name,
            )
            self.after(0, lambda: self._on_export_done(path, None))
        except IOError as e:
            logger.error("Export failed: %s", e)
            self.after(0, lambda: self._on_export_done(path, e))

    def _on_export_done(self, path: str, error: Exception | None) -> None:
        self._export_btn.configure(state="normal", text="⬇  Export Excel")
        if error:
            messagebox.showerror("Export failed", str(error))
            return
        if messagebox.askyesno("Export complete", f"Saved to {path}\n\nOpen file?"):
            os.startfile(path)  # noqa: S606 (user-initiated, Windows-only by spec)
