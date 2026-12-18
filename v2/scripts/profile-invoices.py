"""Profile a deterministic sample without printing customer data."""
import argparse
import collections
import json
import random
import re
import sys
from pathlib import Path

import pdfplumber
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from parser import parse

args = argparse.ArgumentParser()
args.add_argument("folder", type=Path)
args.add_argument("--per-folder", type=int, default=12)
args.add_argument("--render", type=Path)
args.add_argument("--layouts", type=Path)
options = args.parse_args()
folders = collections.defaultdict(list)
for path in options.folder.rglob("*.pdf"):
    folders[path.parent].append(path)
rng = random.Random(42)
layouts = {}
for folder, files in sorted(folders.items()):
    selected = rng.sample(sorted(files), min(options.per_folder, len(files)))
    counts = collections.Counter()
    for index, path in enumerate(selected):
        try:
            with pdfplumber.open(path) as pdf:
                counts["pages_" + str(len(pdf.pages))] += 1
                if index == 0 and options.render:
                    options.render.mkdir(parents=True, exist_ok=True)
                    pdf.pages[0].to_image(resolution=110).save(options.render / (str(len(folders)) + "-" + folder.name.replace(" ", "_") + ".png"))
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    for marker in ("Tax invoice for", "Credit memo for", "Receipt for", "Subtotal:", "IGST", "CGST", "SGST", "Tax Invoice ID", "Account ID:", "Payment method"):
                        if marker.lower() in text.lower():
                            counts["marker:" + marker] += 1
            records = parse(str(path))
            if options.layouts:
                category = ("missing_id" if any(not r.get("number") for r in records) else
                            "credit" if any(r["kind"] == "credit_memo" for r in records) else "standard")
                if category not in layouts:
                    with pdfplumber.open(path) as pdf:
                        lines = []
                        for page in pdf.pages:
                            page_lines = (page.extract_text() or "").splitlines()
                            lines.append("[page]")
                            for line in page_lines[:38]:
                                if " for " in line and ("Tax invoice" in line or "Credit memo" in line):
                                    line = line.split(" for ")[0] + " for [redacted]"
                                if "Impressions" in line:
                                    line = re.sub(r"^.*?(?=[\d,]+ Impressions)", "[ad set] ", line)
                                elif re.match(r"^\d+\s+", line):
                                    line = "[line number and campaign] " + line.split()[-1] if line.endswith("INR") else "[line number and campaign]"
                                elif not re.search(r"Account ID|Tax Invoice ID|Document Date|Payment method|Transaction ID|Paid|Failed|Subtotal|IGST|INR|From |^ADS|^FBADS|^\w{3} \d", line, re.I):
                                    line = "[other]"
                                lines.append(re.sub(r"\d", "0", line))
                            for line in page_lines:
                                if options.layouts and "Tax invoice for" in line:
                                    line = "Tax invoice for [redacted]"
                                if re.match(r"^(?:ADS\d|FBADS[-\d])", line) or re.match(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}", line):
                                    lines.append(re.sub(r"\d", "0", line))
                                if re.search(r"Tax Invoice ID|Credit memo|Invoice #|GSTIN|PAN:|Place of Supply|State code|Subtotal|IGST|CGST|SGST|Payment method|Transaction ID|Document Date|Account ID|From |Impressions|HSN|INR|Paid|Failed", line, re.I):
                                    if " for " in line: line = line.split(" for ")[0] + " for [redacted]"
                                    if "Impressions" in line: line = re.sub(r"^.*?(?=[\d,]+ Impressions)", "[ad set] ", line)
                                    lines.append(re.sub(r"\d", "0", line))
                        layouts[category] = "\n".join(lines)
            counts["files"] += 1
            for record in records:
                counts["type:" + record["kind"]] += 1
                for key in ("number", "account", "account_id", "gstin", "date", "subtotal", "tax", "total", "campaign"):
                    if record.get(key) is None:
                        counts["missing:" + key] += 1
        except Exception as exc:
            counts["error:" + type(exc).__name__] += 1
    print(json.dumps({"folder": folder.name, "available": len(files), "sample": len(selected), "counts": dict(counts)}, indent=2))
if options.layouts:
    options.layouts.parent.mkdir(parents=True, exist_ok=True)
    options.layouts.write_text("\n\n".join(k + "\n" + v for k, v in layouts.items()), encoding="utf-8")
