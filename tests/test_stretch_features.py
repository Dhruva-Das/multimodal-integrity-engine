"""OCR, highlighted copies, cross-encoder verification and the zero-shot AI signal (slow)."""

import io
import math

import docx
import pypdfium2 as pdfium
import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from config.engine_config import EngineConfig, LimitsConfig, PdfConfig
from models.enums import MatchLabel, SourceKind
from models.match_models import SentenceEvidence
from services.ingestion.pdf_extractor import extract_pdf
from services.ingestion.pdf_ocr import ocr_available
from services.pipeline import RunOptions, run_pipeline
from tests.test_matching import SOURCE

LINE = "GreenCart opened twelve dark stores in Indore and Bhopal last year."


def _image_only_pdf(path):
    # draw real text, rasterise it, then build a PDF that contains only the picture
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica", 16)
    c.drawString(60, 700, LINE)
    c.save()
    image = pdfium.PdfDocument(buf.getvalue())[0].render(scale=3).to_pil()
    out = canvas.Canvas(str(path), pagesize=A4)
    out.drawImage(ImageReader(image), 0, 0, *A4)
    out.save()


@pytest.mark.slow
@pytest.mark.skipif(not ocr_available(), reason="rapidocr not installed")
def test_ocr_reads_image_only_pdf(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _image_only_pdf(pdf)
    no_ocr = extract_pdf(pdf, PdfConfig(ocr="off"), LimitsConfig())
    assert no_ocr.failed and no_ocr.issues[-1].code.value == "NO_TEXT_LAYER"

    result = extract_pdf(pdf, PdfConfig(), LimitsConfig())
    assert not result.failed
    text = " ".join(u.text for u in result.units).lower()
    assert "dark stores" in text and "indore" in text
    assert result.meta["ocr_pages"] == [1]
    assert result.units[0].location.bboxes


@pytest.mark.slow
def test_annotate_writes_highlighted_copies(tmp_path):
    src, out = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    c = canvas.Canvas(str(src / "a.pdf"), pagesize=A4)
    text = c.beginText(60, 760)
    text.setFont("Helvetica", 10)
    words = SOURCE.split()
    for i in range(0, len(words), 12):
        text.textLine(" ".join(words[i : i + 12]))
    c.drawText(text)
    c.save()
    d = docx.Document()
    d.add_paragraph("Our team looked at grocery delivery in smaller cities over the summer.")
    d.add_paragraph(SOURCE)
    d.save(src / "b.docx")

    run_pipeline(
        RunOptions(
            input_dir=src,
            output_dir=out,
            workers=0,
            ai_enabled=False,
            offline=True,
            reference_dir=tmp_path / "none",
            cache_dir=None,
            annotate=True,
        )
    )
    pdf_copy = out / "highlighted" / "a.pdf.highlighted.pdf"
    docx_copy = out / "highlighted" / "b.docx.highlighted.docx"
    assert pdf_copy.exists() and docx_copy.exists()
    annots = PdfReader(str(pdf_copy)).pages[0].get("/Annots")
    assert annots and len(annots) >= 3
    marked = [
        r
        for p in docx.Document(str(docx_copy)).paragraphs
        for r in p.runs
        if r.font.highlight_color is not None
    ]
    assert marked


@pytest.mark.slow
def test_cross_encoder_promotes_clear_paraphrase():
    from services.matching.verifier import verify_suspects
    from tests.doc_factory import make_doc

    cfg = EngineConfig()
    a = make_doc(
        "a.docx", "The company's main advantage comes from owning its supply chain end to end."
    )
    b = make_doc(
        "b.docx", "Its core competitive edge is that it controls the whole supply chain itself."
    )

    class E:  # minimal stand-in for EmbeddedDoc
        def __init__(self, doc):
            self.doc = doc

    ev = SentenceEvidence(
        "a.docx",
        0,
        "b.docx",
        [0],
        SourceKind.PEER,
        MatchLabel.PARAPHRASE_SUSPECT,
        0.76,
        0.76,
        0.1,
        0.2,
        0.3,
    )
    verify_suspects([ev], {"a.docx": E(a)}, {"b.docx": E(b)}, cfg.evidence.cross_encoder, 0.5)
    assert ev.cross_score is not None and 0 <= ev.cross_score <= 1
    assert ev.label is MatchLabel.PARAPHRASE


@pytest.mark.slow
def test_zero_shot_criterion_is_finite():
    from services.ai_detection.zero_shot import get_zero_shot

    crit, tokens = get_zero_shot(EngineConfig().ai.zero_shot_model).criterion(SOURCE)
    assert math.isfinite(crit) and tokens > 30
