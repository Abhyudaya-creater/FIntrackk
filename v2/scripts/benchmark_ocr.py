"""Local OCR benchmark. Rasterizes text PDFs as a proxy for scanned invoices."""
import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from parser import extract
from ocr import recognize

HASHES = {
    "det": "92078b7355007ccfffcd4c8cd441a3afd4538904d06881b29a155e1e679907c2",
    "rec": "eef444829dbbe18d7fea59a3f6eb75647518d2b3a9568d27c92e42940204894b",
}


def download(folder):
    import requests
    folder.mkdir(parents=True, exist_ok=True)
    for kind, digest in HASHES.items():
        name = f"PP-OCRv6_{kind}_medium.onnx"
        target = folder / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/{kind}/{name}"
        response = requests.get(url, timeout=120)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {name}")
        target.write_bytes(response.content)


def main():
    import pdfplumber
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--pages", type=int, default=6)
    p.add_argument("--medium-dir", type=Path, required=True)
    p.add_argument("--download-medium", action="store_true")
    p.add_argument("--tiers", nargs="+", choices=("small", "medium", "tesseract"), default=("small", "medium"))
    args = p.parse_args()
    if args.download_medium:
        download(args.medium_dir)
    files = sorted(args.folder.rglob("*.pdf"))
    random.Random(42).shuffle(files)
    samples = []
    for path in files:
        with pdfplumber.open(path) as pdf:
            if not pdf.pages:
                continue
            page = pdf.pages[0]
            original = page.extract_text() or ""
            kind = "credit_memo" if original.startswith("Credit memo for") else "invoice"
            if not original.startswith(("Tax invoice for", "Credit memo for")):
                continue
            samples.append((page.to_image(resolution=160).original.copy(), extract(original, kind), kind))
        if len(samples) >= args.pages:
            break
    fields = ("number", "account_id", "gstin", "date", "subtotal", "tax", "total")
    for tier in args.tiers:
        times = []
        correct = {k: 0 for k in fields}
        eligible = {k: 0 for k in fields}
        tess = None
        if tier == "tesseract":
            import tesserocr
            tess = tesserocr.PyTessBaseAPI(path=str(args.medium_dir.resolve()), lang="eng")
        for image, truth, kind in samples:
            start = time.perf_counter()
            if tess:
                tess.SetImage(image)
                text = tess.GetUTF8Text()
            else:
                text, _ = recognize(image, tier, str(args.medium_dir.resolve()) if tier == "medium" else None)
            times.append(round(time.perf_counter() - start, 3))
            result = extract(text, kind)
            for field in fields:
                if truth.get(field) is not None:
                    eligible[field] += 1
                    correct[field] += result.get(field) == truth[field]
        print(json.dumps({"tier": tier, "seconds_per_page": times, "correct": correct, "eligible": eligible}), flush=True)
        if tess:
            tess.End()


if __name__ == "__main__":
    main()
