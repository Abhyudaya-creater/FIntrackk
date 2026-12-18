"""Extract Meta invoice documents and campaign lines from text PDFs."""
import re
import hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import pdfplumber

DATE = r"[A-Za-z]{3}\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[AP]M"
NUMBER = r"[A-Z]{2,5}\d{2,4}-\d{6,12}"
GSTIN = r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]"
KNOWN_BILLER_SHA256 = "d859ebd27aaf714a46c60dd5e70768de9399924a4a5932b320f8357b74c102d5"
MONEY = r"[\d,]+\.\d{2}"


def match(text, pattern):
    found = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return found.group(1).strip() if found else None


def paise(value):
    if value is None:
        return None
    try:
        return int((Decimal(value.replace(",", "")) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except InvalidOperation:
        return None


def campaign_lines(text):
    """Read numbered campaign headings, their date ranges and all ad set rows."""
    lines = text.splitlines()
    result = []
    campaign = None
    for index, line in enumerate(lines):
        line = line.strip()
        heading = re.match(r"^(\d{1,4})\s+(.+)$", line)
        if heading and "Impressions" not in line:
            following = " ".join(lines[index + 1:index + 4])
            if re.search(r"\bFrom\s+[A-Za-z]{3}\s+\d", following, re.I):
                name = re.sub(r"\s+" + MONEY + r"\s+INR\s*$", "", heading.group(2)).strip()
                campaign = {"line_number": int(heading.group(1)), "campaign": name,
                            "date_from": None, "date_to": None}
                continue
        if campaign and line.startswith("From "):
            dates = re.search(r"From\s+(" + DATE + r")\s+to\s+(" + DATE + r")", line, re.I)
            if dates:
                campaign["date_from"], campaign["date_to"] = dates.groups()
            continue
        item = re.match(r"^(.+?)\s+([\d,]+)\s+Impressions\s+(" + MONEY + r")\s+INR", line, re.I)
        if campaign and item:
            result.append(dict(campaign, ad_set=item.group(1).strip(),
                               impressions=int(item.group(2).replace(",", "")), amount=paise(item.group(3))))
    return result


def extract(text, kind):
    date_text = match(text, r"Document Date\s+(" + DATE + r")")
    date_iso = None
    if date_text:
        try:
            date_iso = datetime.strptime(date_text, "%b %d, %Y, %I:%M %p").isoformat(timespec="minutes")
        except ValueError:
            pass
    number = match(text, r"Tax Invoice ID\s+(" + NUMBER + r")")
    if not number:
        footer = match(text, r"Invoice #\s*FBADS-(\d{2,4}-\d{6,12})")
        if footer:
            number = "ADS" + footer
    # The customer and biller can appear on the same extracted line, in either order.
    tax_ids = re.findall(r"GSTIN\s*:\s*(" + GSTIN + r")", text, re.I)
    tax_ids = [value.upper() for value in tax_ids]
    gstin = next((value for value in tax_ids if hashlib.sha256(value.encode()).hexdigest() != KNOWN_BILLER_SHA256), None)
    biller_gstin = next((value for value in tax_ids if hashlib.sha256(value.encode()).hexdigest() == KNOWN_BILLER_SHA256), None)
    subtotal = paise(match(text, r"Subtotal:\s*(" + MONEY + r")\s+INR"))
    igst = paise(match(text, r"IGST\s*\(\d+%\):\s*(" + MONEY + r")\s+INR"))
    cgst = paise(match(text, r"CGST\s*\(\d+%\):\s*(" + MONEY + r")\s+INR"))
    sgst = paise(match(text, r"SGST\s*\(\d+%\):\s*(" + MONEY + r")\s+INR"))
    taxes = [n for n in (igst, cgst, sgst) if n is not None]
    tax = sum(taxes) if taxes else None
    # The standalone amount above Subtotal is the printed document total.
    printed = paise(match(text, r"^\s*(" + MONEY + r")\s+INR\s*\nSubtotal:"))
    calculated = subtotal + tax if subtotal is not None and tax is not None else None
    total = printed if printed is not None else calculated
    items = campaign_lines(text)
    warnings = []
    if not number:
        warnings.append("Tax invoice ID not found; check the source or use the transaction reference.")
    if total is None or subtotal is None or tax is None:
        warnings.append("One or more financial fields are missing.")
    if printed is not None and calculated is not None and abs(printed - calculated) > 1:
        warnings.append("Printed total differs from subtotal plus tax.")
    if not gstin:
        warnings.append("Customer GSTIN not found.")
    if not date_iso:
        warnings.append("Document date not found.")
    if not items and kind == "invoice":
        warnings.append("Campaign lines could not be extracted.")
    status = "Credit Memo" if kind == "credit_memo" else (
        "Failed" if re.search(r"^Failed\s*$", text, re.M) else
        "Paid" if re.search(r"^Paid\s*$", text, re.M) else "Pending")
    account_id = match(text, r"Account ID:[ \t]*([\d]+(?:[ \t]+[\d]+)*)")
    if account_id:
        account_id = re.sub(r"\s+", "", account_id)
        if len(account_id) > 20:
            account_id = None
    return {
        "kind": kind, "number": number,
        "account": match(text, r"(?:Tax invoice for|Credit memo for)\s+([^\n]+)"),
        "account_id": account_id,
        "gstin": gstin, "pan": gstin[2:12] if gstin else None,
        "biller_gstin": biller_gstin,
        "biller_pan": biller_gstin[2:12] if biller_gstin else None,
        "supply": match(text, r"Place of Supply\s*:\s*([A-Za-z ]+?)(?=\s+(?:GSTIN|PAN|State code)|\n|$)"),
        "state_code": match(text, r"State code\s*:\s*(\d{2})"),
        "date": date_iso, "date_text": date_text,
        "transaction_id": match(text, r"(\d{14,20}-\d{14,20})"),
        "payment_method": match(text, r"Payment method\s+([^\n]+)"),
        "product_type": match(text, r"Product Type\s+([^\n]+)"),
        "hsn_sac": match(text, r"HSN code/SAC code:\s*(\d+)"),
        "status": status, "campaign": items[0]["campaign"] if items else None,
        "impressions": sum(item["impressions"] for item in items) if items else None,
        "subtotal": subtotal, "tax": tax, "igst": igst, "cgst": cgst, "sgst": sgst,
        "total": total, "printed_total": printed, "lines": items, "warnings": warnings,
    }


def source_locations(pdf, pages, record):
    """Locate printed values on text pages; retain all matches for ambiguous values."""
    values = {k: record.get(k) for k in ("number", "account", "account_id", "gstin", "date_text")}
    for key in ("subtotal", "printed_total", "igst", "cgst", "sgst"):
        amount = record.get(key)
        if type(amount) is int:
            values[key] = f"{amount // 100:,}.{amount % 100:02d}"
    locations = {}
    for key, value in values.items():
        if not value:
            continue
        variants = [str(value)]
        if key in ("subtotal", "printed_total", "igst", "cgst", "sgst"):
            variants.append(str(value).replace(",", ""))
        pattern = r"(?<![\w.])(?:" + "|".join(re.escape(v).replace(r"\ ", r"\s+") for v in dict.fromkeys(variants)) + r")(?![\w.])"
        found = []
        for index in pages:
            page = pdf.pages[index]
            for hit in page.search(pattern, case=False) or []:
                found.append({"page": index + 1, "x": hit["x0"] / page.width,
                              "y": hit["top"] / page.height,
                              "w": (hit["x1"] - hit["x0"]) / page.width,
                              "h": (hit["bottom"] - hit["top"]) / page.height})
                if len(found) >= 3:
                    break
            if len(found) >= 3:
                break
        if found:
            locations[key] = found
    return locations


def parse(path, ocr_mode="fast"):
    documents = []
    current = None
    used_ocr = False
    low_confidence = False
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) > 250:
            raise ValueError("PDF exceeds the 250 page limit.")
        for page_index, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if len(text.strip()) < 30 and page.images:
                from ocr import recognize
                text, confidence = recognize(page.to_image(resolution=160).original,
                                             "small" if ocr_mode == "enhanced" else "fast")
                used_ocr = True
                low_confidence |= confidence < 0.95
            if not text.strip():
                if page.images:
                    raise ValueError(f"Page {page_index + 1} contains an image but no readable text. Review the PDF.")
                continue
            first = text.strip().splitlines()[0]
            if first.startswith(("Tax invoice for", "Credit memo for")):
                kind = "credit_memo" if first.startswith("Credit memo for") else "invoice"
                # Some exports repeat the invoice header on continuation pages.
                number = match(text, r"Tax Invoice ID\s+(" + NUMBER + r")")
                if current and current["kind"] == kind and number and number == current["number"]:
                    current["text"] += "\n" + text
                    current["pages"].append(page_index)
                else:
                    current = {"kind": kind, "number": number, "text": text, "pages": [page_index]}
                    documents.append(current)
            elif current:
                other_number = match(text, r"Tax Invoice ID\s+(" + NUMBER + r")")
                if re.search(r"(?:Tax invoice for|Credit memo for)", text, re.I) or (
                    other_number and current["number"] and other_number != current["number"]
                ):
                    raise ValueError(f"Ambiguous document boundary on page {page_index + 1}. Split the PDF and import again.")
                current["text"] += "\n" + text
                current["pages"].append(page_index)
            else:
                raise ValueError("Unrecognized PDF layout. A Meta invoice header was not found.")
        if not documents:
            raise ValueError("No recognizable invoice text found.")
        records = []
        for document in documents:
            record = extract(document["text"], document["kind"])
            record["source_pages"] = [i + 1 for i in document["pages"]]
            record["page_count"] = len(pdf.pages)
            record["locations"] = source_locations(pdf, document["pages"], record)
            records.append(record)
    if used_ocr:
        for record in records:
            record["extraction"] = "text_and_ocr"
            # OCR can confuse digits and letters even when confidence is high.
            record["warnings"].append("OCR used: verify invoice ID, GSTIN and amounts before saving.")
            if low_confidence:
                record["warnings"].append("Low OCR confidence detected.")
    return records
