"""PDF text extraction.

pypdfium2 opens the file first (fast, tolerant, tells us about passwords and
page count). pdfminer.six then extracts text with layout analysis, which keeps
two-column pages in reading order. A page falls back to pypdfium2 when pdfminer
fails on it or returns garbage. Every kept line keeps its page, block (paragraph)
and line number, so matches can be cited as "p.3 ¶2 l.4-9".
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pypdfium2 as pdfium
from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTTextBox, LTTextLine

from config.engine_config import LimitsConfig, PdfConfig
from models.document_models import ExtractionResult, Issue, Location, TextUnit
from models.enums import IssueCode, Modality, PageSource, Severity
from services.ingestion.pdf_furniture import PdfLine, remove_furniture
from services.ingestion.pdf_ocr import ocr_available, ocr_page

logger = logging.getLogger(__name__)

STAGE = "extract.pdf"
_GARBLED = re.compile(r"\(cid:\d+\)|�|[-]")
PDFIUM_PASSWORD_ERROR = 4  # FPDF_ERR_PASSWORD


def _issue(code, severity, message, hint=None) -> Issue:
    return Issue(code, severity, message, STAGE, hint)


def _garbled_frac(text: str) -> float:
    if not text:
        return 0.0
    hits = sum(len(m.group(0)) for m in _GARBLED.finditer(text))
    return hits / len(text)


def _pdfminer_pages(path: Path, n_pages: int) -> tuple[dict[int, list[PdfLine]], int | None]:
    """Lines per page from pdfminer. Returns the page where it broke, if it did."""
    pages: dict[int, list[PdfLine]] = {}
    params = LAParams(boxes_flow=0.5, detect_vertical=False)
    page_no = 0
    try:
        for page_no, layout in enumerate(extract_pages(str(path), laparams=params), start=1):
            if page_no > n_pages:
                break
            lines: list[PdfLine] = []
            block = 0
            for element in layout:
                if not isinstance(element, LTTextBox):
                    continue
                block += 1
                for item in element:
                    if isinstance(item, LTTextLine):
                        text = item.get_text().strip()
                        if text:
                            lines.append(PdfLine(text, page_no, block, *item.bbox, layout.height))
            pages[page_no] = lines
    except Exception as exc:  # pdfminer can die on one malformed page
        logger.warning("pdfminer stopped at page %s of %s: %s", page_no + 1, path.name, exc)
        return pages, page_no + 1
    return pages, None


def _pdfium_page_lines(page, page_no: int) -> list[PdfLine]:
    """Rebuild lines from pdfium text rectangles (used as a fallback)."""
    textpage = page.get_textpage()
    height = page.get_height()
    runs = []
    for i in range(textpage.count_rects()):
        left, bottom, right, top = textpage.get_rect(i)
        text = textpage.get_text_bounded(left, bottom, right, top).strip()
        if text:
            runs.append((round(bottom), left, bottom, right, top, text))
    runs.sort(key=lambda r: (-r[0], r[1]))

    lines: list[PdfLine] = []
    block, last_bottom, line_h = 0, None, 12.0
    for _, left, bottom, right, top, text in runs:
        if lines and abs(bottom - lines[-1].y0) < 2:
            prev = lines[-1]
            prev.text += " " + text
            prev.x1 = max(prev.x1, right)
            continue
        if last_bottom is None or last_bottom - bottom > 1.8 * line_h:
            block += 1
        line_h = max(top - bottom, 6.0)
        last_bottom = bottom
        lines.append(PdfLine(text, page_no, block, left, bottom, right, top, height))
    return lines


def _ocr_empty_pages(pdf, pages: list[list[PdfLine]], cfg: PdfConfig) -> list[int]:
    """Run OCR on pages without a usable text layer. Returns the pages it filled."""
    if cfg.ocr == "off" or not ocr_available():
        return []
    filled = []
    for i, lines in enumerate(pages):
        if sum(len(ln.text) for ln in lines) >= cfg.min_chars_per_page:
            continue
        try:
            ocr_lines = ocr_page(pdf[i], i + 1, cfg.ocr_dpi)
        except Exception as exc:
            logger.warning("OCR failed on page %s: %s", i + 1, exc)
            continue
        if ocr_lines:
            pages[i] = ocr_lines
            filled.append(i + 1)
    return filled


def extract_pdf(path: str | Path, cfg: PdfConfig, limits: LimitsConfig) -> ExtractionResult:
    path = Path(path)
    result = ExtractionResult(extractor="pdfminer.six+pypdfium2")

    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        if (
            getattr(exc, "err_code", None) == PDFIUM_PASSWORD_ERROR
            or "password" in str(exc).lower()
        ):
            result.issues.append(
                _issue(
                    IssueCode.ENCRYPTED,
                    Severity.ERROR,
                    "PDF is password protected",
                    "Ask the submitter for an unprotected copy",
                )
            )
        else:
            result.issues.append(
                _issue(
                    IssueCode.CORRUPTED,
                    Severity.ERROR,
                    f"PDF could not be opened: {exc}",
                    "Re-export the file from the original document",
                )
            )
        return result

    with pdf:
        n_pages = len(pdf)
        result.meta["n_pages"] = n_pages
        if n_pages == 0:
            result.issues.append(_issue(IssueCode.CORRUPTED, Severity.ERROR, "PDF has no pages"))
            return result
        if n_pages > limits.max_pages:
            result.issues.append(
                _issue(
                    IssueCode.LIMIT_TRUNCATED,
                    Severity.WARNING,
                    f"only the first {limits.max_pages} of {n_pages} pages were processed",
                )
            )
            n_pages = limits.max_pages

        pdfium_text = {}
        for i in range(n_pages):
            try:
                pdfium_text[i + 1] = pdf[i].get_textpage().get_text_range()
            except Exception:
                pdfium_text[i + 1] = ""

        miner_pages, broke_at = _pdfminer_pages(path, n_pages)

        pages: list[list[PdfLine]] = []
        fallback_pages: list[int] = []
        for page_no in range(1, n_pages + 1):
            lines = miner_pages.get(page_no, [])
            miner_chars = sum(len(ln.text) for ln in lines)
            ref_chars = len(pdfium_text[page_no].strip())
            bad = (
                (broke_at is not None and page_no >= broke_at)
                or (ref_chars and miner_chars < cfg.fallback_char_ratio * ref_chars)
                or _garbled_frac(" ".join(ln.text for ln in lines)) > cfg.garbled_frac
            )
            if bad and ref_chars:
                try:
                    lines = _pdfium_page_lines(pdf[page_no - 1], page_no)
                    fallback_pages.append(page_no)
                except Exception as exc:
                    logger.warning("pdfium fallback failed on page %s: %s", page_no, exc)
            pages.append(lines)

        ocr_pages = _ocr_empty_pages(pdf, pages, cfg)

    if ocr_pages:
        result.issues.append(
            _issue(IssueCode.EXTRACTOR_FALLBACK, Severity.INFO, f"OCR used for pages {ocr_pages}")
        )
        result.meta["ocr_pages"] = ocr_pages
    if fallback_pages:
        result.issues.append(
            _issue(
                IssueCode.EXTRACTOR_FALLBACK,
                Severity.INFO,
                f"pypdfium2 used for pages {fallback_pages}",
            )
        )
        result.meta["fallback_pages"] = fallback_pages

    empty_pages = [
        i + 1
        for i, lines in enumerate(pages)
        if sum(len(ln.text) for ln in lines) < cfg.min_chars_per_page
    ]
    if len(empty_pages) == len(pages):
        result.issues.append(
            _issue(
                IssueCode.NO_TEXT_LAYER,
                Severity.ERROR,
                "no extractable text; looks like a scanned or image-only PDF",
                "OCR found no readable text (or rapidocr is not installed); submit a PDF with a text layer",
            )
        )
        return result
    if empty_pages:
        result.issues.append(
            _issue(
                IssueCode.PARTIAL_TEXT_LAYER,
                Severity.WARNING,
                f"pages without extractable text: {empty_pages}",
            )
        )
        result.meta["pages_without_text"] = empty_pages

    all_text = " ".join(ln.text for page in pages for ln in page)
    if _garbled_frac(all_text) > cfg.garbled_frac:
        result.issues.append(
            _issue(
                IssueCode.GARBLED_TEXT,
                Severity.WARNING,
                "some text could not be decoded (unmapped font glyphs)",
            )
        )

    pages, removed = remove_furniture(pages, cfg)
    result.meta["removed_furniture"] = removed
    result.units = _to_units(pages)
    return result


def _to_units(pages: list[list[PdfLine]]) -> list[TextUnit]:
    units: list[TextUnit] = []
    for page_lines in pages:
        for line_no, line in enumerate(page_lines, start=1):
            nxt = page_lines[line_no] if line_no < len(page_lines) else None
            if nxt is None:
                brk = "\n\n"  # page end
            elif nxt.block != line.block:
                brk = "\n\n"  # paragraph end
            else:
                brk = "\n"
            loc = Location(
                Modality.PDF,
                page_start=line.page,
                page_end=line.page,
                page_source=PageSource.PDF,
                paragraph_start=line.block,
                paragraph_end=line.block,
                line_start=line_no,
                line_end=line_no,
                bboxes=[(line.page, line.x0, line.y0, line.x1, line.y1)],
            )
            units.append(TextUnit(line.text, loc, "body", brk))
    return units
