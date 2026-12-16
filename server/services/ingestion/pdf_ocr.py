"""OCR for image-only PDF pages (scans, photos of printouts).

Pages are rendered with pypdfium2 and read with RapidOCR (Apache-2.0, ONNX,
pip-only). Box coordinates are converted back to PDF points so OCR'd lines get
the same page / line numbers and highlight boxes as normal text. If rapidocr
isn't installed the page is simply flagged as needing OCR.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from services.ingestion.pdf_furniture import PdfLine

logger = logging.getLogger(__name__)
MIN_CONFIDENCE = 0.5


def ocr_available() -> bool:
    try:
        import rapidocr  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR

    return RapidOCR()


def ocr_page(page, page_no: int, dpi: int = 250) -> list[PdfLine]:
    height = page.get_height()
    scale = 72.0 / dpi
    image = page.render(scale=dpi / 72.0).to_numpy()
    result = _engine()(image)
    if result.boxes is None or not len(result.boxes):
        return []

    boxes = []
    for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
        text = (text or "").strip()
        if not text or score < MIN_CONFIDENCE:
            continue
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        top, bottom = min(ys) * scale, max(ys) * scale
        boxes.append((top, min(xs) * scale, max(xs) * scale, bottom, text))
    boxes.sort(key=lambda b: (round(b[0] / 4), b[1]))  # rows first, then left to right

    lines: list[PdfLine] = []
    block, last_bottom = 0, None
    for top, x0, x1, bottom, text in boxes:
        line_h = max(bottom - top, 6.0)
        if last_bottom is None or top - last_bottom > 1.2 * line_h:
            block += 1
        last_bottom = bottom
        # image y grows downwards; PDF y grows upwards
        lines.append(PdfLine(text, page_no, block, x0, height - bottom, x1, height - top, height))
    return lines
