"""ui/screens/dashboard.py — Screen 1: KPI cards + charts + recent table."""
import datetime

import customtkinter as ctk
import matplotlib.ticker as mticker

from config import COLOUR, NA_PLACEHOLDER
from ui.components.chart_frame import ChartFrame
from ui.components.data_table import DataTable
from ui.components.kpi_card import KpiCard

_STATUS_TAG = {"Paid": "paid", "Failed": "failed", "Credit Memo": "credit", "Pending": "pending"}


def _pick_scale(max_value: float) -> tuple[float, str]:
    """
    Pick a compact (divisor, suffix) pair sized to the data, instead of a
    fixed "always millions" scale — a small client's spend would otherwise
    round to "0.0M" and look like zero.
    """
    if max_value >= 1_000_000:
        return 1_000_000, "M"
    if max_value >= 1_000:
        return 1_000, "K"
    return 1, ""


def _format_scaled(value: float, divisor: float, suffix: str) -> str:
    if not value:
        return "0" if divisor == 1 else ""
    if divisor == 1:
        return f"{value:,.0f}"
    return f"{value / divisor:.1f}{suffix}"


class DashboardScreen(ctk.CTkFrame):
    """Top-level KPI summary, charts, and recent invoices."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)

        # ── Header ───────────────────────────────────────────────────────
        # Generous spacing + a clear size hierarchy (large bold title, small
        # grey metadata, prominent action button) instead of everything
        # competing at a similar small size.
        header = ctk.CTkFrame(body, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(28, 22))
        title_block = ctk.CTkFrame(header, fg_color="transparent")
        title_block.pack(side="left")
        ctk.CTkLabel(title_block, text="Dashboard", font=ctk.CTkFont(size=30, weight="bold"),
                     text_color=COLOUR["text_dark"]).pack(side="left")
        self._updated_label = ctk.CTkLabel(title_block, text="", font=ctk.CTkFont(size=14),
                                            text_color=COLOUR["text_mid"])
        self._updated_label.pack(side="left", padx=(20, 0))
        ctk.CTkButton(header, text="🔄  Refresh", width=132, height=42, corner_radius=8,
                       font=ctk.CTkFont(size=14, weight="bold"),
                       command=self.refresh, fg_color=COLOUR["accent"],
                       hover_color=COLOUR["accent_hover"]).pack(side="right")

        # ── KPI row ──────────────────────────────────────────────────────
        # Equal-width grid columns (not a fixed-width wrap layout) so the 4
        # cards always fill the row edge-to-edge with an equal gap. A
        # mobile-style 2/1-column reflow isn't meaningful here: the app
        # enforces a 1100px minimum window width (see InvoiceApp.minsize),
        # and 4 cards fit comfortably even at that floor.
        kpi_row = ctk.CTkFrame(body, fg_color="transparent")
        kpi_row.grid(row=1, column=0, sticky="ew", padx=28, pady=(0, 22))
        # minsize is a floor (enough for the label text), not a cap —
        # weight=1 lets columns grow to fill extra width on a wide screen.
        # Kept modest: the content area at this app's enforced 1100px
        # minimum window width is ~880px, and this lives inside a
        # vertically-scrolling viewport with no horizontal scroll, so a
        # too-generous floor here would push the 4th card off-screen
        # instead of just looking cosy. KPI values that are too long for
        # the resulting card width auto-shrink their font (see KpiCard).
        for col in range(4):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="kpi", minsize=200)
        kpi_row.grid_rowconfigure(0, minsize=129)  # 172 - 1/4

        self._kpi_invoices = KpiCard(kpi_row, "Total Invoices", "0", "",
                                      accent_colour=COLOUR["accent"])
        self._kpi_spend = KpiCard(kpi_row, "Total Spend", "₹0", "all time",
                                   accent_colour=COLOUR["success"])
        self._kpi_igst = KpiCard(kpi_row, "IGST Recoverable", "₹0", "18% of subtotal",
                                  accent_colour=COLOUR["warning"])
        self._kpi_clients = KpiCard(kpi_row, "Active Clients", "0", "companies",
                                     accent_colour=COLOUR["chart_purple"])
        for index, card in enumerate((self._kpi_invoices, self._kpi_spend, self._kpi_igst, self._kpi_clients)):
            card.grid(row=0, column=index, sticky="nsew", padx=6)

        # ── Charts row ───────────────────────────────────────────────────
        charts_row = ctk.CTkFrame(body, fg_color="transparent")
        charts_row.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 16))
        charts_row.grid_columnconfigure(0, weight=3)
        charts_row.grid_columnconfigure(1, weight=2)

        monthly_card = ctk.CTkFrame(charts_row, fg_color=COLOUR["card_bg"], corner_radius=12,
                                     border_width=1, border_color=COLOUR["border"])
        monthly_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        monthly_card.grid_columnconfigure(0, weight=1)
        monthly_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(monthly_card, text="📊  Monthly Spend", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=COLOUR["text_dark"]).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))
        self._monthly_chart = ChartFrame(monthly_card, figsize=(6, 3), border_width=0, fg_color="transparent")
        self._monthly_chart.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        client_card = ctk.CTkFrame(charts_row, fg_color=COLOUR["card_bg"], corner_radius=12,
                                    border_width=1, border_color=COLOUR["border"])
        client_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        client_card.grid_columnconfigure(0, weight=3)
        client_card.grid_columnconfigure(1, weight=2)
        client_card.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(client_card, text="🥧  Client-wise Spend", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=COLOUR["text_dark"]).grid(row=0, column=0, columnspan=2, sticky="w",
                                                            padx=16, pady=(14, 4))
        self._client_chart = ChartFrame(client_card, figsize=(3.4, 3), border_width=0, fg_color="transparent")
        self._client_chart.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=(0, 8))
        self._client_legend = ctk.CTkFrame(client_card, fg_color="transparent")
        self._client_legend.grid(row=1, column=1, sticky="nw", padx=(4, 14), pady=(4, 8))

        # ── Recent invoices card ─────────────────────────────────────────
        recent_card = ctk.CTkFrame(body, fg_color=COLOUR["card_bg"], corner_radius=12,
                                    border_width=1, border_color=COLOUR["border"])
        recent_card.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 24))
        recent_card.grid_columnconfigure(0, weight=1)

        recent_header = ctk.CTkFrame(recent_card, fg_color="transparent")
        recent_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        ctk.CTkLabel(recent_header, text="🧾  Recent invoices", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=COLOUR["text_dark"]).pack(side="left")
        view_all = ctk.CTkLabel(recent_header, text="View all invoices →",
                                 text_color=COLOUR["accent"], font=ctk.CTkFont(size=12, weight="bold"),
                                 cursor="hand2")
        view_all.pack(side="right")
        view_all.bind("<Button-1>", lambda e: self.app.show_screen("Invoices"))

        self._recent_table = DataTable(
            recent_card, columns=["Tax Invoice ID", "Client", "Date", "Subtotal", "IGST", "Total", "Status"],
            col_widths={"Tax Invoice ID": 160, "Client": 240, "Date": 170, "Subtotal": 100,
                        "IGST": 100, "Total": 100, "Status": 100},
            height=10,
        )
        self._recent_table.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 16))

    def refresh(self) -> None:
        """Re-query KPIs, monthly spend, client spend, and recent invoices."""
        kpis = self.db.fetch_dashboard_kpis()
        self._kpi_invoices.update(f"{kpis['total_invoices']:,}")
        self._kpi_spend.update(f"₹{kpis['total_spend']:,.2f}")
        self._kpi_igst.update(f"₹{kpis['total_igst']:,.2f}")
        self._kpi_clients.update(f"{kpis['total_clients']:,}")

        self._draw_monthly_chart(self.db.fetch_monthly_spend(limit_months=6))
        self._draw_client_chart(self.db.fetch_client_spend())

        self._recent_table.clear()
        for index, row in enumerate(self.db.fetch_invoices()[:10]):
            tag = _STATUS_TAG.get(row["payment_status"], "alt" if index % 2 else "pending")
            self._recent_table.insert_row([
                row["tax_invoice_id"], row["account_name"] or NA_PLACEHOLDER,
                row["document_date"] or NA_PLACEHOLDER,
                f"₹{(row['subtotal_amount'] or 0):,.2f}", f"₹{(row['igst_amount'] or 0):,.2f}",
                f"₹{(row['total_paid_amount'] or 0):,.2f}", row["payment_status"],
            ], tags=(tag,))

        self._updated_label.configure(text=f"🕐  Last updated: {datetime.datetime.now():%I:%M %p}")

    def _draw_monthly_chart(self, monthly: list[dict]) -> None:
        axes = self._monthly_chart.get_axes()
        ax = axes[0]
        ax.set_facecolor(COLOUR["card_bg"])
        labels = [f"{m['month_name'][:3]} {m['year']}" for m in monthly]
        values = [m["total_spend"] or 0 for m in monthly]

        ax.set_axisbelow(True)
        ax.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.5, color=COLOUR["border"])
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(COLOUR["border"])
        ax.spines["bottom"].set_color(COLOUR["border"])

        divisor, suffix = _pick_scale(max(values) if values else 0)

        bars = ax.bar(labels, values, color=COLOUR["chart_blue"], width=0.5, label="Total Spend")
        if values:
            ax.bar_label(bars, labels=[_format_scaled(v, divisor, suffix) for v in values],
                         padding=3, fontsize=8, color=COLOUR["text_dark"])
            ax.set_ylim(0, max(values) * 1.25)

        ax.yaxis.set_major_formatter(
            mticker.FuncFormatter(lambda v, _pos: _format_scaled(v, divisor, suffix))
        )
        unit_label = {"M": "₹ (in millions)", "K": "₹ (in thousands)", "": "₹"}[suffix]
        ax.set_ylabel(unit_label, fontsize=8, color=COLOUR["text_mid"])
        ax.tick_params(axis="x", labelsize=8, colors=COLOUR["text_mid"])
        ax.tick_params(axis="y", labelsize=8, colors=COLOUR["text_mid"])
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=1,
                  frameon=False, fontsize=8, labelcolor=COLOUR["text_mid"])
        self._monthly_chart.get_figure().tight_layout()
        self._monthly_chart.draw()

    def _draw_client_chart(self, clients: list[dict]) -> None:
        axes = self._client_chart.get_axes()
        ax = axes[0]
        ax.set_facecolor(COLOUR["card_bg"])
        palette = [COLOUR["chart_blue"], COLOUR["chart_green"], COLOUR["chart_amber"],
                   COLOUR["chart_purple"], COLOUR["chart_coral"], COLOUR["chart_grey"]]
        top5 = clients[:5]
        others_total = sum((c["total_spend"] or 0) for c in clients[5:])
        names = [c["account_name"] for c in top5]
        values = [c["total_spend"] or 0 for c in top5]
        if others_total > 0:
            names.append("Others")
            values.append(others_total)
        colours = palette[:len(values)]

        if values:
            ax.pie(values, colors=colours, autopct="%1.0f%%", pctdistance=0.8,
                   wedgeprops=dict(width=0.4, edgecolor=COLOUR["card_bg"], linewidth=2),
                   textprops={"fontsize": 8, "color": "white", "weight": "bold"})
        ax.set_title("")
        self._client_chart.get_figure().tight_layout()
        self._client_chart.draw()

        for widget in self._client_legend.winfo_children():
            widget.destroy()
        for name, colour in zip(names, colours):
            row = ctk.CTkFrame(self._client_legend, fg_color="transparent")
            row.pack(anchor="w", pady=3, fill="x")
            ctk.CTkLabel(row, text="●", text_color=colour, font=ctk.CTkFont(size=13)).pack(side="left")
            ctk.CTkLabel(row, text=name, text_color=COLOUR["text_mid"], font=ctk.CTkFont(size=11),
                         anchor="w").pack(side="left", padx=(6, 0))
