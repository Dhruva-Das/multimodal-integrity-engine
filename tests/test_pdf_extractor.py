from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from config.engine_config import LimitsConfig, PdfConfig
from models.enums import IssueCode
from services.ingestion.pdf_extractor import extract_pdf


def _make_pdf(path: Path, pages: int = 4) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for p in range(1, pages + 1):
        c.drawString(72, height - 40, "GreenCart Case Study | Team 12 | Confidential")
        c.drawString(72, height - 120, f"Body paragraph on page {p} about dark store economics.")
        c.drawString(72, height - 136, "It continues on a second line with more detail.")
        c.drawString(width / 2, 30, f"Page {p} of {pages}")
        c.showPage()
    c.save()


def test_extracts_lines_and_strips_furniture(tmp_path):
    pdf = tmp_path / "report.pdf"
    _make_pdf(pdf)
    result = extract_pdf(pdf, PdfConfig(), LimitsConfig())

    assert not result.failed
    texts = [u.text for u in result.units]
    assert not any("Confidential" in t for t in texts)
    assert not any(t.startswith("Page ") for t in texts)
    assert any("dark store economics" in t for t in texts)
    assert len(result.meta["removed_furniture"]) == 8

    first = result.units[0]
    assert first.location.page_start == 1
    assert first.location.line_start == 1
    assert first.location.bboxes


def test_empty_and_corrupt_files_fail_cleanly(tmp_path):
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    junk = tmp_path / "junk.pdf"
    junk.write_bytes(b"%PDF-1.7\nthis is not really a pdf")

    for path in (empty, junk):
        result = extract_pdf(path, PdfConfig(), LimitsConfig())
        assert result.failed
        assert result.issues[0].code is IssueCode.CORRUPTED
