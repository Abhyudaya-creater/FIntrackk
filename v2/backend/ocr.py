"""Offline OCR for image-only PDF pages. One cached CPU engine per worker."""
from functools import lru_cache
from pathlib import Path
from statistics import median
import os

MODEL_DIR = Path(__file__).resolve().parent / "ocr_models"


@lru_cache(maxsize=2)
def engine(tier="small", model_dir=None):
    from rapidocr import RapidOCR

    folder = Path(model_dir) if model_dir else MODEL_DIR
    det = folder / f"PP-OCRv6_det_{tier}.onnx"
    rec = folder / f"PP-OCRv6_rec_{tier}.onnx"
    if not det.is_file() or not rec.is_file():
        raise ValueError("Offline OCR models are missing. Reinstall the V2 worker.")
    return RapidOCR(params={
        "Global.use_cls": False,
        "Global.model_root_dir": str(folder),
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        "Det.model_path": str(det),
        "Rec.model_path": str(rec),
    })


@lru_cache(maxsize=1)
def tesseract():
    os.environ.setdefault("OMP_THREAD_LIMIT", "2")
    import tesserocr
    if not (MODEL_DIR / "eng.traineddata").is_file():
        raise ValueError("Offline English OCR data is missing. Reinstall the V2 worker.")
    return tesserocr.PyTessBaseAPI(path=str(MODEL_DIR), lang="eng")


def recognize(image, tier="fast", model_dir=None):
    """Return spatially ordered text and confidence from a PIL image."""
    if tier == "fast":
        api = tesseract()
        api.SetImage(image.convert("RGB"))
        return api.GetUTF8Text(), api.MeanTextConf() / 100
    import numpy as np

    output = engine(tier, model_dir)(np.asarray(image.convert("RGB")))
    if output.boxes is None or not output.txts:
        return "", 0.0
    entries = []
    for box, text, score in zip(output.boxes, output.txts, output.scores):
        xs, ys = box[:, 0], box[:, 1]
        entries.append((float(ys.mean()), float(xs.min()), float(ys.max() - ys.min()), text, float(score)))
    height = median(max(1, e[2]) for e in entries)
    lines = []
    for entry in sorted(entries, key=lambda e: (e[0], e[1])):
        if not lines or abs(entry[0] - lines[-1][0][0]) > height * 0.55:
            lines.append([entry])
        else:
            lines[-1].append(entry)
    text = "\n".join(" ".join(e[3] for e in sorted(line, key=lambda e: e[1])) for line in lines)
    return text, sum(e[4] for e in entries) / len(entries)
