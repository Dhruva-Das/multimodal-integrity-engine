"""Matching on real MiniLM embeddings (slow: loads the encoder)."""

import pytest

from config.engine_config import EngineConfig
from models.enums import MatchLabel, Modality
from services.matching.corpus import embed_documents
from services.matching.labeler import label_pair
from services.matching.matcher import run_matching
from services.representation.chunker import build_chunks
from services.representation.encoder import get_encoder
from services.representation.windows import build_windows
from tests.doc_factory import make_doc, original_text

SOURCE = (
    "GreenCart's core competitive advantage relies on vertical integration of its suppliers. "
    "By owning the dairy and vegetable supply, the company controls freshness and cost. "
    "Dark stores sit within two kilometres of most customers in each city. "
    "This density lets riders complete more orders per hour than rivals manage. "
    "As a result, delivery costs per order fell by nearly a third in one year."
)
UNRELATED = (
    "The monsoon arrived two weeks late across the western ghats this year. "
    "Farmers delayed sowing paddy and many switched to shorter-duration millet varieties. "
    "Reservoir levels in the region stayed below their ten-year average until August. "
    "State agencies released seed subsidies and advised staggered irrigation schedules. "
    "Rainfall finally recovered in September, though too late for some early crops."
)
PARAPHRASE = (
    "Riders finish far more deliveries every hour than competing services because of that density. "
    "Most shoppers live less than two kilometres from one of the firm's dark stores. "
    "Its main edge comes from integrating suppliers vertically into the business. "
    "Controlling the vegetable and milk supply gives the firm a grip on cost and freshness. "
    "Consequently the cost of each delivery dropped by close to one third within a year."
)


def _prepare(docs, enc, cfg):
    for d in docs:
        build_windows(d, cfg.segment, enc.count_tokens)
        build_chunks(d, cfg.segment, enc.count_tokens)
    return embed_documents(docs, enc)


def test_labeler_rules():
    cfg = EngineConfig()
    th, lex = cfg.model_thresholds, cfg.lexical
    assert label_pair(0.99, 0.95, 0.95, 0.97, th, lex) is MatchLabel.VERBATIM
    assert label_pair(0.90, 0.9, 0.6, 0.7, th, lex) is MatchLabel.NEAR_VERBATIM
    assert label_pair(0.84, 0.8, 0.1, 0.3, th, lex) is MatchLabel.PARAPHRASE
    assert label_pair(0.75, 0.82, 0.1, 0.3, th, lex) is MatchLabel.PARAPHRASE
    assert label_pair(0.75, 0.75, 0.1, 0.3, th, lex) is MatchLabel.PARAPHRASE_SUSPECT
    assert label_pair(0.5, 0.6, 0.0, 0.2, th, lex) is None


@pytest.mark.slow
def test_verbatim_paraphrase_and_unrelated():
    cfg = EngineConfig()
    enc = get_encoder(cfg.embedder.name)
    src = make_doc("src.docx", f"{original_text(1, 6)}\n\n{SOURCE}\n\n{original_text(2, 6)}")
    copy = make_doc("copy.pdf", f"{original_text(3, 8)}\n\n{SOURCE}", Modality.PDF)
    para = make_doc("para.docx", PARAPHRASE)
    other = make_doc("other.docx", UNRELATED)
    edocs = _prepare([src, copy, para, other], enc, cfg)

    result = run_matching(edocs, edocs, enc, cfg)
    copy_matches = [m for m in result.matches["copy.pdf"] if m.source.doc_id == "src.docx"]
    assert copy_matches and copy_matches[0].label is MatchLabel.VERBATIM
    assert copy_matches[0].words >= 60

    para_matches = [m for m in result.matches.get("para.docx", []) if m.source.doc_id == "src.docx"]
    covered = {i for m in para_matches for i in m.query.sentence_ids}
    assert len(covered) >= 3, [
        (e.query_sid, e.label, e.cos, e.cos_window)
        for e in result.evidence
        if e.query_doc == "para.docx"
    ]
    assert any(m.reordered for m in para_matches)
    assert all(m.jaccard < 0.5 for m in para_matches)

    assert "other.docx" not in result.matches
    assert all(m.source.doc_id != "other.docx" for ms in result.matches.values() for m in ms)
    assert all(m.query.doc_id != m.source.doc_id for ms in result.matches.values() for m in ms)
