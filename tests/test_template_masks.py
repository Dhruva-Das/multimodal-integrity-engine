"""Truth table for template / boilerplate detection (design doc §10.5)."""

from config.engine_config import MaskConfig
from models.enums import Flag, MaskLabel
from services.masking.citation_lines import is_citation_line
from services.masking.mask_runner import apply_masks
from tests.doc_factory import CITATIONS, HEADER, make_doc, original_text


def _template_docs(n, answer_sentences=12, start_seed=0):
    return [
        make_doc(
            f"t{i}.docx",
            f"{HEADER}\n\n{CITATIONS}\n\n{original_text(start_seed + i, answer_sentences)}",
        )
        for i in range(n)
    ]


def _header_masked(doc):
    return all(s.mask is MaskLabel.TEMPLATE for s in doc.sentences if s.text in HEADER)


def test_shared_header_in_five_docs_is_template():
    docs = _template_docs(5)
    report = apply_masks(docs, MaskConfig())
    assert all(_header_masked(d) for d in docs)
    for d in docs:
        answers = [s for s in d.sentences if s.text.startswith("Point")]
        assert answers and all(s.mask is None for s in answers)
        cites = [s for s in d.sentences if s.text.startswith(("Kumar", "Mehta", "Singh"))]
        assert cites and all(s.mask is MaskLabel.BIBLIOGRAPHY for s in cites)
    assert any(c.label == "TEMPLATE" and c.df == 5 for c in report.clusters)
    assert not any(Flag.VERIFY_AUTO_TEMPLATE in d.flags for d in docs)


def test_template_still_found_in_mixed_batch_of_fifteen():
    docs = _template_docs(5) + [make_doc(f"o{i}.docx", original_text(100 + i)) for i in range(10)]
    apply_masks(docs, MaskConfig())
    assert all(_header_masked(d) for d in docs[:5])


def test_short_answers_under_long_header_still_template():
    docs = _template_docs(5, answer_sentences=8)  # header ~45-50% of each doc
    apply_masks(docs, MaskConfig())
    assert all(_header_masked(d) for d in docs)


def test_identical_documents_are_never_template():
    text = original_text(7, 15)
    docs = [make_doc(f"copy{i}.docx", text) for i in range(5)]
    docs += [make_doc(f"o{i}.docx", original_text(200 + i)) for i in range(3)]
    apply_masks(docs, MaskConfig())
    assert all(s.mask is None for d in docs for s in d.sentences)


def test_ring_copying_after_header_is_not_masked():
    ring_para = original_text(999, 5)
    docs = []
    for i in range(5):
        body = original_text(i, 10)
        if i < 3:
            body = f"{ring_para}\n\n{body}"
        docs.append(make_doc(f"r{i}.docx", f"{HEADER}\n\n{body}"))
    apply_masks(docs, MaskConfig())
    assert all(_header_masked(d) for d in docs)
    ring_sentences = [s for d in docs[:3] for s in d.sentences if s.text in ring_para]
    assert ring_sentences and all(s.mask is None for s in ring_sentences)


def test_header_in_only_two_docs_is_left_alone():
    docs = _template_docs(2)
    apply_masks(docs, MaskConfig())
    assert not any(s.mask is MaskLabel.TEMPLATE for d in docs for s in d.sentences)


def test_short_shared_line_is_boilerplate():
    line = "This report was prepared for the GreenCart Challenge 2026 first round."
    docs = [make_doc(f"b{i}.docx", f"{original_text(i)}\n\n{line}") for i in range(6)]
    apply_masks(docs, MaskConfig())
    for d in docs:
        assert d.sentences[-1].mask is MaskLabel.BOILERPLATE


def test_citation_line_detection():
    assert is_citation_line("Kumar, R. (2021). Dark stores in India. Journal of Retail, 4(2).")
    assert is_citation_line("[3] World Bank, Logistics Performance Index, 2023.")
    assert is_citation_line("See https://doi.org/10.1016/j.jretai.2021.01.004 for details.")
    assert not is_citation_line("GreenCart grew 40% in 2023 because rider density improved.")
    assert is_citation_line(
        "Congressional Research Service (2021). Supply Chain Bottlenecks at U.S. Ports."
    )
    assert is_citation_line(
        "USDA Economic Research Service (2021). Food Spending Fell in 2020. Amber Waves."
    )
    assert not is_citation_line(
        "The Federal Maritime Commission (2015) studied delays at port truck gates."
    )
    assert not is_citation_line("Sales rose sharply (2021). Margins did not follow.")
