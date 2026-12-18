"""ui/screens/clients.py — Screen 3: per-client aggregated view."""
import customtkinter as ctk

from config import COLOUR, NA_PLACEHOLDER
from ui.components.data_table import DataTable


class ClientsScreen(ctk.CTkFrame):
    """Companies table with a detail panel for the selected client's invoices."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(body, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        ctk.CTkLabel(header, text="Clients", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=COLOUR["text_dark"]).pack(side="left")
        self._count_label = ctk.CTkLabel(header, text="", text_color=COLOUR["text_mid"])
        self._count_label.pack(side="left", padx=12)

        self._clients_table = DataTable(
            body,
            columns=["Client Name", "Account ID", "GSTIN", "PAN", "Invoices",
                     "Total Spend", "IGST", "Last Invoice"],
            col_widths={"Client Name": 260, "Account ID": 160, "GSTIN": 160, "PAN": 110,
                        "Invoices": 80, "Total Spend": 120, "IGST": 110, "Last Invoice": 170},
            height=10,
        )
        self._clients_table.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        self._clients_table.set_on_row_double_click(self._on_client_selected)
        self._clients_table.tree.bind("<<TreeviewSelect>>", self._on_select_event)

        detail_frame = ctk.CTkFrame(body, fg_color=COLOUR["card_bg"], corner_radius=8)
        detail_frame.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 20))
        detail_frame.grid_columnconfigure(0, weight=1)
        detail_frame.grid_rowconfigure(1, weight=1)

        self._detail_summary = ctk.CTkLabel(detail_frame, text="Select a client to view details",
                                             text_color=COLOUR["text_mid"])
        self._detail_summary.grid(row=0, column=0, sticky="w", padx=14, pady=(10, 6))

        self._detail_table = DataTable(
            detail_frame,
            columns=["Tax Invoice ID", "Date", "Status", "Subtotal", "IGST", "Total"],
            col_widths={"Tax Invoice ID": 160, "Date": 170, "Status": 100,
                        "Subtotal": 100, "IGST": 100, "Total": 100},
            height=8,
        )
        self._detail_table.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))

        self._account_name_by_iid: dict[str, str] = {}

    def refresh(self) -> None:
        """Re-query db.fetch_clients() and repopulate the clients table."""
        self._clients_table.clear()
        self._account_name_by_iid.clear()
        clients = self.db.fetch_clients()
        self._count_label.configure(text=f"{len(clients)} client(s)")
        for index, client in enumerate(clients):
            tag = "alt" if index % 2 else "pending"
            iid = self._clients_table.insert_row([
                client["name"], client["account_id"],
                client["gstin"] or NA_PLACEHOLDER, client["pan"] or NA_PLACEHOLDER,
                client["invoice_count"], f"₹{(client['total_spend'] or 0):,.2f}",
                f"₹{(client['total_igst'] or 0):,.2f}", client["last_invoice_date"] or NA_PLACEHOLDER,
            ], tags=(tag,))
            self._account_name_by_iid[iid] = client["name"]

    def _on_select_event(self, event) -> None:
        selected = self._clients_table.tree.selection()
        if selected:
            self._on_client_selected(selected[0])

    def _on_client_selected(self, iid: str) -> None:
        account_name = self._account_name_by_iid.get(iid)
        if not account_name:
            return
        invoices = self.db.fetch_invoices(company=account_name)
        total_spend = sum((row["total_paid_amount"] or 0) for row in invoices)
        total_igst = sum((row["igst_amount"] or 0) for row in invoices)
        self._detail_summary.configure(
            text=f"{account_name}  —  {len(invoices)} invoice(s)  |  "
                 f"Spend: ₹{total_spend:,.2f}  |  IGST: ₹{total_igst:,.2f}"
        )
        self._detail_table.clear()
        for index, row in enumerate(invoices):
            tag = "alt" if index % 2 else "pending"
            self._detail_table.insert_row([
                row["tax_invoice_id"], row["document_date"] or NA_PLACEHOLDER, row["payment_status"],
                f"₹{(row['subtotal_amount'] or 0):,.2f}", f"₹{(row['igst_amount'] or 0):,.2f}",
                f"₹{(row['total_paid_amount'] or 0):,.2f}",
            ], tags=(tag,))
