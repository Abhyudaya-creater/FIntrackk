"""
core/exporter.py

ExcelExporter takes a list of sqlite3.Row objects and writes a formatted xlsx.
"""
import logging
import os
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from config import COLUMNS, COL_MAP, COL_WIDTHS, NA_PLACEHOLDER

logger = logging.getLogger(__name__)

_MONTH_ORDER = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

_NUMERIC_COLUMNS = {"Impressions", "Subtotal Amount", "IGST Amount (18%)", "Total Paid Amount"}


class ExcelExporter:
    """Writes filtered invoice rows into a formatted, multi-sheet xlsx workbook."""

    META_BLUE = "1877F2"
    ALT_ROW_BLUE = "EBF3FB"
    PAID_GREEN = "E6F4EA"
    FAILED_RED = "FCE8E6"
    CREDIT_AMBER = "FFF3E0"
    PENDING_GREY = "F5F5F5"

    @classmethod
    def export(cls, rows: list, output_path: str, by_month: bool = True,
               include_igst_summary: bool = True, ca_firm_name: str = "") -> None:
        """Main export entry point."""
        try:
            wb = Workbook()
            wb.remove(wb.active)

            all_sheet = wb.create_sheet("All Invoices")
            cls._write_invoice_sheet(all_sheet, rows, ca_firm_name)

            if by_month:
                grouped: dict[tuple[str, int], list] = defaultdict(list)
                for row in rows:
                    grouped[(row["month_name"] or "Unknown", row["year"] or 0)].append(row)

                def sort_key(item):
                    (month, year), _ = item
                    month_idx = _MONTH_ORDER.index(month) if month in _MONTH_ORDER else -1
                    return (year, month_idx)

                for (month, year), month_rows in sorted(grouped.items(), key=sort_key):
                    sheet_name = f"{month} {year}" if year else month
                    sheet_name = sheet_name[:31]
                    sheet = wb.create_sheet(sheet_name)
                    cls._write_invoice_sheet(sheet, month_rows, ca_firm_name)

            if include_igst_summary:
                igst_sheet = wb.create_sheet("IGST Summary")
                cls._write_igst_summary_sheet(igst_sheet, rows, ca_firm_name)

            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            wb.save(output_path)
        except OSError as e:
            raise IOError(f"Cannot write to {output_path}. Choose a different location.") from e

    @classmethod
    def _write_invoice_sheet(cls, ws: Worksheet, rows: list, ca_firm_name: str = "") -> None:
        """Write one formatted invoice sheet."""
        thin_border = Border(
            left=Side(style="thin", color="CCCCCC"),
            right=Side(style="thin", color="CCCCCC"),
            top=Side(style="thin", color="CCCCCC"),
            bottom=Side(style="thin", color="CCCCCC"),
        )
        header_fill = PatternFill(start_color=cls.META_BLUE, end_color=cls.META_BLUE, fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)

        for col_idx, header in enumerate(COLUMNS, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        ws.row_dimensions[1].height = 32

        for row_offset, row in enumerate(rows, start=0):
            excel_row = row_offset + 2
            status = row["payment_status"]
            if status == "Paid":
                row_fill = PatternFill(start_color=cls.PAID_GREEN, end_color=cls.PAID_GREEN, fill_type="solid")
            elif status == "Failed":
                row_fill = PatternFill(start_color=cls.FAILED_RED, end_color=cls.FAILED_RED, fill_type="solid")
            elif status == "Credit Memo":
                row_fill = PatternFill(start_color=cls.CREDIT_AMBER, end_color=cls.CREDIT_AMBER, fill_type="solid")
            elif excel_row % 2 == 0:
                row_fill = PatternFill(start_color=cls.ALT_ROW_BLUE, end_color=cls.ALT_ROW_BLUE, fill_type="solid")
            else:
                row_fill = None

            for col_idx, header in enumerate(COLUMNS, start=1):
                db_col = COL_MAP[header]
                value = row[db_col]
                if value is None:
                    value = NA_PLACEHOLDER
                cell = ws.cell(row=excel_row, column=col_idx, value=value)
                cell.border = thin_border
                if row_fill:
                    cell.fill = row_fill
                if header == "Account ID":
                    cell.number_format = "@"
                elif header in _NUMERIC_COLUMNS:
                    cell.number_format = "#,##0.00"

        total_row = len(rows) + 3
        bold_blue = Font(bold=True, color=cls.META_BLUE)
        top_border = Border(top=Side(style="medium", color=cls.META_BLUE))
        for header in ("Impressions", "Subtotal Amount", "IGST Amount (18%)", "Total Paid Amount"):
            col_idx = COLUMNS.index(header) + 1
            col_letter = get_column_letter(col_idx)
            cell = ws.cell(row=total_row, column=col_idx,
                            value=f"=SUM({col_letter}2:{col_letter}{len(rows) + 1})")
            cell.font = bold_blue
            cell.border = top_border
            cell.number_format = "#,##0.00"

        ws.freeze_panes = "A2"
        for header, width_px in COL_WIDTHS.items():
            col_idx = COLUMNS.index(header) + 1
            ws.column_dimensions[get_column_letter(col_idx)].width = width_px / 7

    @classmethod
    def _write_igst_summary_sheet(cls, ws: Worksheet, rows: list, ca_firm_name: str = "") -> None:
        """Write the IGST Summary sheet, grouped by client x month x year."""
        headers = [
            "Client Name", "Account ID", "Month", "Year", "Invoice Count",
            "Subtotal (INR)", "IGST @ 18% (INR)", "Total Paid (INR)",
        ]
        thin_border = Border(
            left=Side(style="thin", color="CCCCCC"),
            right=Side(style="thin", color="CCCCCC"),
            top=Side(style="thin", color="CCCCCC"),
            bottom=Side(style="thin", color="CCCCCC"),
        )
        header_fill = PatternFill(start_color=cls.META_BLUE, end_color=cls.META_BLUE, fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        ws.row_dimensions[1].height = 32

        grouped: dict[tuple, dict] = defaultdict(lambda: {
            "account_id": None, "count": 0, "subtotal": 0.0, "igst": 0.0, "total": 0.0,
        })
        for row in rows:
            key = (row["account_name"], row["month_name"], row["year"])
            entry = grouped[key]
            entry["account_id"] = row["account_id"]
            entry["count"] += 1
            entry["subtotal"] += row["subtotal_amount"] or 0.0
            entry["igst"] += row["igst_amount"] or 0.0
            entry["total"] += row["total_paid_amount"] or 0.0

        grand_subtotal = grand_igst = grand_total = 0.0
        excel_row = 2
        for (account_name, month, year), entry in sorted(grouped.items(), key=lambda kv: (kv[0][0] or "")):
            values = [account_name, entry["account_id"], month, year, entry["count"],
                      entry["subtotal"], entry["igst"], entry["total"]]
            for col_idx, value in enumerate(values, start=1):
                if value is None:
                    value = NA_PLACEHOLDER
                cell = ws.cell(row=excel_row, column=col_idx, value=value)
                cell.border = thin_border
                if col_idx == 2:
                    cell.number_format = "@"
                elif col_idx in (6, 7, 8):
                    cell.number_format = "#,##0.00"
            grand_subtotal += entry["subtotal"]
            grand_igst += entry["igst"]
            grand_total += entry["total"]
            excel_row += 1

        bold_blue = Font(bold=True, color=cls.META_BLUE)
        top_border = Border(top=Side(style="medium", color=cls.META_BLUE))
        ws.cell(row=excel_row, column=1, value="Grand Total").font = bold_blue
        for col_idx, value in ((6, grand_subtotal), (7, grand_igst), (8, grand_total)):
            cell = ws.cell(row=excel_row, column=col_idx, value=value)
            cell.font = bold_blue
            cell.border = top_border
            cell.number_format = "#,##0.00"

        ws.freeze_panes = "A2"
        for col_idx in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col_idx)].width = 20
