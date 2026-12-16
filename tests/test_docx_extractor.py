import docx
from docx.enum.text import WD_BREAK

from config.engine_config import DocxConfig
from models.enums import IssueCode, PageSource
from services.ingestion.docx_extractor import extract_docx


def _make_docx(path, with_break=True):
    d = docx.Document()
    d.add_heading("Market Analysis", level=1)
    d.add_paragraph("Quick commerce depends on dense demand around each dark store.")
    table = d.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Orders per day"
    table.cell(0, 1).text = "1,200"
    if with_break:
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    d.add_heading("Recommendation", level=1)
    d.add_paragraph("Expand to three more tier-2 cities next year.")
    d.save(path)


def test_paragraphs_tables_headings_and_pages(tmp_path):
    path = tmp_path / "a.docx"
    _make_docx(path)
    result = extract_docx(path, DocxConfig())

    assert not result.failed
    texts = [u.text for u in result.units]
    assert "Orders per day" in texts and "1,200" in texts
    last = result.units[-1]
    assert last.text.startswith("Expand to three")
    assert last.location.page_start == 2
    assert last.location.page_source is PageSource.EXPLICIT
    assert last.location.heading_path == ["Recommendation"]
    assert last.location.paragraph_start == len(texts)


def test_pages_are_estimated_without_breaks(tmp_path):
    path = tmp_path / "b.docx"
    _make_docx(path, with_break=False)
    result = extract_docx(path, DocxConfig())
    assert result.units[-1].location.page_source is PageSource.ESTIMATED
    assert result.units[-1].location.page_start == 1


def test_broken_docx(tmp_path):
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"PK\x03\x04 not really a zip")
    result = extract_docx(bad, DocxConfig())
    assert result.failed and result.issues[0].code is IssueCode.CORRUPTED
