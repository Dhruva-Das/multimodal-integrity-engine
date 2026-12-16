from config.engine_config import SegmentConfig
from models.document_models import Document, Location, TextUnit
from models.enums import FileKind, Modality
from services.normalization.document_assembler import assemble
from services.normalization.match_text import normalize_for_matching
from services.normalization.segmenter import segment_document
from services.normalization.sentence_splitter import split_sentences


def _pdf_unit(text, page, line, block=1, brk="\n"):
    loc = Location(
        Modality.PDF,
        page_start=page,
        page_end=page,
        paragraph_start=block,
        paragraph_end=block,
        line_start=line,
        line_end=line,
    )
    return TextUnit(text, loc, "body", brk)


def test_spoken_and_written_numbers_normalise_the_same():
    assert normalize_for_matching("four point two percent") == normalize_for_matching("4.2%")
    assert normalize_for_matching("Twenty five thousand riders") == "25000 riders"
    assert normalize_for_matching("1,200 orders per day") == "1200 orders per day"


def test_match_text_strips_citations_fillers_and_spelling():
    a = normalize_for_matching("Um, the organisation grew fast (Smith et al., 2020).")
    b = normalize_for_matching("The organization grew fast [3].")
    assert a == b


def test_dehyphenation_and_offsets():
    units = [
        _pdf_unit("Dark stores improve manage-", 1, 1),
        _pdf_unit("ment of inventory.", 1, 2, brk="\n\n"),
    ]
    asm = assemble(units)
    assert asm.text == "Dark stores improve management of inventory."
    loc = asm.location(0, len(asm.text))
    assert (loc.line_start, loc.line_end) == (1, 2)


def test_sentence_spans_respect_paragraphs():
    text = (
        "GreenCart launched in Indore. It now runs twelve dark stores.\n\nMargins are thin today."
    )
    spans = split_sentences(text)
    assert [text[s:e] for s, e in spans] == [
        "GreenCart launched in Indore.",
        "It now runs twelve dark stores.",
        "Margins are thin today.",
    ]


def test_segment_document_carries_page_and_line_locations():
    units = [
        _pdf_unit("Our first point is that rider", 1, 9, block=2),
        _pdf_unit("utilisation drives unit economics.", 1, 10, block=2, brk="\n\n"),
        _pdf_unit("A second page starts with a new", 2, 1, block=1),
        _pdf_unit("sentence about pricing power.", 2, 2, block=1, brk="\n\n"),
    ]
    doc = Document(
        "a.pdf",
        None,
        "a.pdf",
        "x",
        FileKind.PDF,
        ".pdf",
        modality=Modality.PDF,
        meta={"units": units},
    )
    segment_document(doc, SegmentConfig())
    first, second = doc.sentences
    assert (first.location.page_start, first.location.line_start, first.location.line_end) == (
        1,
        9,
        10,
    )
    assert first.location.paragraph_start == 2
    assert second.location.page_start == 2
    assert "utilization" in first.match_text
