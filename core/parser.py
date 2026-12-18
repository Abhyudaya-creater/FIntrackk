"""
core/parser.py

InvoiceParser converts a Meta Ads invoice PDF into structured dicts.

Key facts about the PDF format (observed from real invoices):
  - Billed to Facebook India Online Services Pvt. Ltd., GSTIN 29ABCDE1234F1Z5
  - Customer is always in Maharashtra (state code 27, GSTIN starts with 27)
  - A single PDF may contain BOTH a tax invoice (pages 1-N) AND a credit memo
    (last page). They must be parsed as separate records.
  - The date format is: "Apr 1, 2026, 12:25 AM"
  - Transaction ID shape: 14-20 digits HYPHEN 14-20 digits
  - Tax Invoice ID shape: 2-5 uppercase letters + 2-4 digits + hyphen + 6-10 digits
    e.g. ADS486-000000, ADS416-000000
  - Subtotal and IGST always appear as: "Subtotal: X.XX INR" / "IGST (18%): X.XX INR"
  - The word "Paid" appears in status badge AND in text. Use anchored patterns.
  - Multiple campaigns per invoice — each is a numbered line item.
  - Ad sets appear indented below their campaign line.
"""
import logging
import re
from datetime import datetime
from typing import Optional

import pdfplumber

from config import BILLER, COLUMNS

logger = logging.getLogger(__name__)

# Some invoice templates (observed: the "QR code duplicate payment" variant)
# print Place of Supply as a state abbreviation instead of the full name used
# by the standard template. Normalized here so the exported/displayed value
# is consistent regardless of which template produced the source PDF.
_STATE_ABBREVIATIONS = {
    "MH": "Maharashtra",
}


class InvoiceParser:
    """Parses Meta Ads invoice PDFs into structured invoice/credit-memo dicts."""

    # ── Static regex helpers ──────────────────────────────────────────────────

    @staticmethod
    def _rx(text: str, pattern: str, group: int = 1, flags: int = re.IGNORECASE) -> str:
        """Return first match group, or 'Not Found'."""
        match = re.search(pattern, text, flags)
        if match:
            return match.group(group).strip()
        return "Not Found"

    @staticmethod
    def _num(value_str: Optional[str]) -> Optional[float]:
        """Convert '12,700.00' -> 12700.0. Return None if 'Not Found' or unparseable."""
        if not value_str or value_str == "Not Found":
            return None
        try:
            return float(value_str.replace(",", ""))
        except ValueError:
            return None

    @staticmethod
    def _month_year(date_str: str) -> tuple[str, Optional[int]]:
        """Parse 'Apr 1, 2026, 12:25 AM' -> ('April', 2026)."""
        if not date_str or date_str == "Not Found":
            return "Unknown", None
        try:
            dt = datetime.strptime(date_str, "%b %d, %Y, %I:%M %p")
            return dt.strftime("%B"), dt.year
        except ValueError:
            match = re.search(r"([A-Za-z]{3})\s+\d{1,2},\s+(\d{4})", date_str)
            if match:
                try:
                    month_dt = datetime.strptime(match.group(1), "%b")
                    return month_dt.strftime("%B"), int(match.group(2))
                except ValueError:
                    pass
        return "Unknown", None

    # ── Core parse method ─────────────────────────────────────────────────────

    @classmethod
    def parse(cls, pdf_path: str) -> list[dict]:
        """
        Parse one PDF file. Returns a list of dicts - usually 1 entry (the
        tax invoice), but may include a second entry if a credit memo page exists.
        """
        invoice_pages: list[str] = []
        credit_memo_pages: list[str] = []
        continuation_pages: list[str] = []

        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if not text.strip():
                    continue
                first_line = text.strip().splitlines()[0]
                if first_line.startswith("Tax invoice for"):
                    invoice_pages.append(text)
                elif first_line.startswith("Credit memo for"):
                    credit_memo_pages.append(text)
                else:
                    continuation_pages.append(text)

        if not invoice_pages and not credit_memo_pages and not continuation_pages:
            raise ValueError(f"No extractable text in {pdf_path}. The PDF may be scanned.")

        output: list[dict] = []

        invoice_text = "\n".join(invoice_pages + continuation_pages)
        if invoice_text.strip():
            output.append(cls._extract(invoice_text, "invoice"))

        for page_text in credit_memo_pages:
            output.append(cls._extract(page_text, "credit_memo"))

        return output

    @classmethod
    def _extract(cls, text: str, document_type: str) -> dict:
        """Extract all 25 fields + metadata from a text block."""
        account_name = cls._rx(text, r"(?:Tax invoice for|Credit memo for|Receipt for)\s+([^\n]+)")
        account_id = cls._rx(text, r"Account ID:\s+(\d+)")

        tax_invoice_id = cls._rx(
            text, r"(?<!Original )Tax Invoice ID\s+([A-Z]{2,5}\d{2,4}-\d{6,10})",
            flags=re.UNICODE,
        )

        document_date = cls._rx(text, r"([A-Za-z]{3}\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[AP]M)")
        transaction_id = cls._rx(text, r"(\d{14,20}-\d{14,20})")
        payment_method = cls._rx(text, r"Payment method\s+([^\n]+)")

        if document_type == "credit_memo":
            payment_status = "Credit Memo"
        elif re.search(r"\bFailed\b", text):
            payment_status = "Failed"
        elif re.search(r"\bPaid\b", text):
            payment_status = "Paid"
        else:
            payment_status = "Pending"

        customer_gstin = cls._rx(text, r"GSTIN:\s+(27[A-Z0-9]+)")
        customer_pan = customer_gstin[2:12] if customer_gstin != "Not Found" and len(customer_gstin) >= 12 else "Not Found"

        place_of_supply = cls._rx(text, r"Place of Supply:?[ \t]*([A-Za-z]+(?:[ \t][A-Za-z]+)*)")
        place_of_supply = _STATE_ABBREVIATIONS.get(place_of_supply, place_of_supply)
        state_code = cls._rx(text, r"State code:?\s+(\d+)")
        product_type = cls._rx(text, r"Product Type\s+([^\n]+)")
        hsn_sac_code = cls._rx(text, r"HSN code/SAC code:\s+(\d+)")
        campaign_name = cls._rx(text, r"HSN code/SAC code:\s*\d+\s*\n1\s+([^\n]+)")
        ad_set_details = cls._rx(text, r"([^\n]*\d[^\n]*Impressions[^\n]*INR)")
        campaign_date_range = cls._rx(text, r"(From\s+[A-Za-z]{3}.*?to\s+[A-Za-z]{3}.*?[AP]M)")

        impressions = cls._num(cls._rx(text, r"([\d,]+)\s+Impressions"))
        subtotal_amount = cls._num(cls._rx(text, r"Subtotal:\s+([\d,.]+)\s+[A-Z]+"))
        igst_amount = cls._num(cls._rx(text, r"IGST\s*\(\d+%\):\s+([\d,.]+)\s+[A-Z]+"))

        total_paid_amount = None
        if subtotal_amount is not None and igst_amount is not None:
            total_paid_amount = round(subtotal_amount + igst_amount, 2)

        month_name, year = cls._month_year(document_date)

        result = {
            "account_name": account_name,
            "account_id": account_id,
            "customer_gstin": customer_gstin,
            "customer_pan": customer_pan,
            "place_of_supply": place_of_supply,
            "state_code": state_code,
            "customer_state": "Maharashtra",
            "tax_invoice_id": tax_invoice_id,
            "document_date": document_date,
            "transaction_id": transaction_id,
            "payment_method": payment_method,
            "payment_status": payment_status,
            "biller_entity": BILLER["entity"],
            "biller_gstin": BILLER["gstin"],
            "biller_pan": BILLER["pan"],
            "biller_address": BILLER["address"],
            "product_type": product_type,
            "hsn_sac_code": hsn_sac_code,
            "campaign_name": campaign_name,
            "ad_set_details": ad_set_details,
            "campaign_date_range": campaign_date_range,
            "impressions": impressions,
            "subtotal_amount": subtotal_amount,
            "igst_amount": igst_amount,
            "total_paid_amount": total_paid_amount,
            "_month": month_name,
            "_year": year,
            "_document_type": document_type,
            "month_name": month_name,
            "year": year,
            "document_type": document_type,
        }
        return result

    @classmethod
    def parse_line_items(cls, text: str) -> list[dict]:
        """Parse all campaign line items from invoice text."""
        items: list[dict] = []
        campaign_blocks = re.finditer(
            r"^(\d+)\s+([A-Z][^\n]+)\n(From[^\n]+)", text, re.MULTILINE
        )
        for block in campaign_blocks:
            line_number = int(block.group(1))
            campaign_name = block.group(2).strip()
            date_range_line = block.group(3).strip()
            date_match = re.search(
                r"From\s+([A-Za-z]{3}\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[AP]M)\s+to\s+"
                r"([A-Za-z]{3}\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[AP]M)",
                date_range_line,
            )
            date_from = date_match.group(1) if date_match else "Not Found"
            date_to = date_match.group(2) if date_match else "Not Found"

            block_start = block.end()
            next_block = re.search(r"^\d+\s+[A-Z]", text[block_start:], re.MULTILINE)
            block_end = block_start + next_block.start() if next_block else len(text)
            block_text = text[block_start:block_end]

            for ad_set_match in re.finditer(
                r"^([^\n]+?)\s+([\d,]+)\s+Impressions\s+([\d,.]+)\s+INR",
                block_text, re.MULTILINE,
            ):
                items.append({
                    "line_number": line_number,
                    "campaign_name": campaign_name,
                    "ad_set_name": ad_set_match.group(1).strip(),
                    "impressions": cls._num(ad_set_match.group(2)),
                    "amount": cls._num(ad_set_match.group(3)),
                    "date_from": date_from,
                    "date_to": date_to,
                })
        return items
