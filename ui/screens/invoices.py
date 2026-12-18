"""ui/screens/invoices.py — Screen 2: full 25-column filterable invoice list."""
import logging
from tkinter import messagebox

import customtkinter as ctk

from config import COLOUR, COLUMNS, COL_MAP, COL_WIDTHS, NA_PLACEHOLDER
from core.exporter import ExcelExporter
from ui.components.data_table import DataTable
from ui.components.wrap_frame import WrapFrame

logger = logging.getLogger(__name__)

_TAG_BY_STATUS = {"Paid": "paid", "Failed": "failed", "Credit Memo": "credit"}

_COMPANY_LABEL_MAX_CHARS = 26


def _truncate_label(text: str, max_chars: int = _COMPANY_LABEL_MAX_CHARS) -> str:
    """Shorten a long dropdown label to max_chars, ending in an ellipsis."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


class InvoicesScreen(ctk.CTkFrame):
    """Filterable, sortable table of all 25 invoice columns."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db
        self._row_by_iid: dict[str, object] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        top_bar = ctk.CTkFrame(body, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 6))
        ctk.CTkLabel(top_bar, text="Invoices", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=COLOUR["text_dark"]).pack(side="left")
        self._count_label = ctk.CTkLabel(top_bar, text="", text_color=COLOUR["text_mid"])
        self._count_label.pack(side="left", padx=12)
        ctk.CTkButton(top_bar, text="Export Filtered", command=self._export_filtered,
                       fg_color=COLOUR["accent"], hover_color=COLOUR["accent_hover"]).pack(side="right")
        ctk.CTkButton(top_bar, text="Delete Selected", command=self._delete_selected,
                       fg_color=COLOUR["danger"]).pack(side="right", padx=8)

        filter_bar = WrapFrame(body, fg_color=COLOUR["card_bg"], corner_radius=8)
        filter_bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 6))

        self._month_var = ctk.StringVar(value="All")
        self._year_var = ctk.StringVar(value="All")
        self._company_var = ctk.StringVar(value="All")
        self._status_var = ctk.StringVar(value="All")
        self._doctype_var = ctk.StringVar(value="All")
        self._company_label_to_name: dict[str, str] = {"All": "All"}

        # Fixed widths + dynamic_resizing=False stop a long selected value
        # (e.g. a long company name) from growing the widget past its cap
        # and shoving the rest of the filter bar off-screen. Each dropdown is
        # built inside its own "chip" frame (with its label) so WrapFrame can
        # wrap label+dropdown pairs together as a single unit.
        for label_text, attr_name, var, width in (
            ("Month:", "_month_menu", self._month_var, 110),
            ("Year:", "_year_menu", self._year_var, 90),
            ("Company:", "_company_menu", self._company_var, 200),
            ("Status:", "_status_menu", self._status_var, 110),
            ("Doc Type:", "_doctype_menu", self._doctype_var, 110),
        ):
            chip = ctk.CTkFrame(filter_bar, fg_color="transparent")
            ctk.CTkLabel(chip, text=label_text, text_color=COLOUR["text_mid"]).pack(side="left", padx=(0, 2))
            menu = ctk.CTkOptionMenu(chip, variable=var, values=["All"], width=width, dynamic_resizing=False)
            menu.pack(side="left")
            setattr(self, attr_name, menu)
            filter_bar.add(chip)

        button_chip = ctk.CTkFrame(filter_bar, fg_color="transparent")
        ctk.CTkButton(button_chip, text="Apply", width=70, command=self.refresh,
                       fg_color=COLOUR["accent"]).pack(side="left", padx=(0, 6))
        ctk.CTkButton(button_chip, text="Clear", width=70, command=self._clear_filters,
                       fg_color=COLOUR["text_mid"]).pack(side="left")
        filter_bar.add(button_chip)

        self._table = DataTable(body, columns=COLUMNS, col_widths=COL_WIDTHS, height=18)
        self._table.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 6))
        self._table.set_on_row_double_click(self._on_row_double_click)

        self._status_bar = ctk.CTkLabel(body, text="", text_color=COLOUR["text_mid"])
        self._status_bar.grid(row=3, column=0, sticky="w", padx=20, pady=(0, 16))

    def refresh(self) -> None:
        """Re-query with current filter state and repopulate the table."""
        self._populate_filter_dropdowns()

        month = None if self._month_var.get() == "All" else self._month_var.get()
        year = None if self._year_var.get() == "All" else int(self._year_var.get())
        company_label = self._company_var.get()
        company = None if company_label == "All" else self._company_label_to_name.get(company_label, company_label)
        status = None if self._status_var.get() == "All" else self._status_var.get()
        doc_type = None if self._doctype_var.get() == "All" else self._doctype_var.get()

        rows = self.db.fetch_invoices(month=month, year=year, company=company,
                                       status=status, doc_type=doc_type)
        self._table.clear()
        self._row_by_iid.clear()

        subtotal = igst = total = 0.0
        for index, row in enumerate(rows):
            tag = _TAG_BY_STATUS.get(row["payment_status"], "pending" if index % 2 == 0 else "alt")
            values = [row[COL_MAP[col]] if row[COL_MAP[col]] is not None else NA_PLACEHOLDER for col in COLUMNS]
            iid = self._table.insert_row(values, tags=(tag,), iid=str(row["id"]))
            self._row_by_iid[iid] = row
            subtotal += row["subtotal_amount"] or 0.0
            igst += row["igst_amount"] or 0.0
            total += row["total_paid_amount"] or 0.0

        total_count = self.db.fetch_dashboard_kpis()["total_invoices"]
        self._count_label.configure(text=f"{len(rows)} of {total_count} invoices")
        self._status_bar.configure(
            text=f"Showing {len(rows)} of {total_count} invoices  |  "
                 f"Subtotal: ₹{subtotal:,.2f}  |  IGST: ₹{igst:,.2f}  |  Total: ₹{total:,.2f}"
        )

    def _populate_filter_dropdowns(self) -> None:
        months = ["All"] + self.db.distinct_values("month_name")
        years = ["All"] + [str(y) for y in self.db.distinct_values("year")]
        statuses = ["All"] + self.db.distinct_values("payment_status")
        doctypes = ["All"] + self.db.distinct_values("document_type")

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

        self._month_menu.configure(values=months)
        self._year_menu.configure(values=years)
        self._company_menu.configure(values=company_labels)
        self._status_menu.configure(values=statuses)
        self._doctype_menu.configure(values=doctypes)

    def _clear_filters(self) -> None:
        self._month_var.set("All")
        self._year_var.set("All")
        self._company_var.set("All")
        self._status_var.set("All")
        self._doctype_var.set("All")
        self.refresh()

    def _on_row_double_click(self, iid: str) -> None:
        row = self._row_by_iid.get(iid)
        if not row:
            return
        popup = ctk.CTkToplevel(self)
        popup.title(f"Invoice {row['tax_invoice_id']}")
        popup.geometry("500x600")
        text = ctk.CTkTextbox(popup, wrap="word")
        text.pack(fill="both", expand=True, padx=10, pady=10)
        for col in COLUMNS:
            value = row[COL_MAP[col]]
            text.insert("end", f"{col}: {value if value is not None else NA_PLACEHOLDER}\n")
        text.configure(state="disabled")

    def _delete_selected(self) -> None:
        selected = self._table.get_selected_ids()
        if not selected:
            messagebox.showinfo("No selection", "Tick the checkbox next to one or more rows to delete.")
            return
        if not messagebox.askyesno("Confirm delete", f"Delete {len(selected)} invoice(s)? This cannot be undone."):
            return
        for iid in selected:
            self.db.delete_invoice(int(iid))
        self.refresh()
        self.app.notify_data_changed()

    def _export_filtered(self) -> None:
        from tkinter import filedialog
        import datetime
        rows = [self._row_by_iid[iid] for iid in self._table.tree.get_children("")]
        if not rows:
            messagebox.showinfo("No data", "No invoices to export.")
            return
        default_name = f"Meta_Invoices_{datetime.datetime.now():%Y%m%d_%H%M%S}.xlsx"
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=default_name,
                                             filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            ca_firm = self.db.get_setting("ca_firm_name", "")
            ExcelExporter.export(rows, path, ca_firm_name=ca_firm)
            messagebox.showinfo("Export complete", f"Saved to {path}")
        except IOError as e:
            logger.error("Export failed: %s", e)
            messagebox.showerror("Export failed", str(e))
