"""Run the matching chain for a set of query documents against a set of sources.

candidates -> per-sentence evidence -> evidence minimum -> passages.
Used twice: peers against peers, and submissions against the reference KB.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from config.engine_config import EngineConfig
from models.match_models import Match, SentenceEvidence
from services.matching.attribution import other_sources
from services.matching.candidates import find_candidates
from services.matching.corpus import EmbeddedDoc, build_window_index
from services.matching.evidence import (
    apply_evidence_minimum,
    collect_evidence,
    downgrade_isolated_paraphrases,
    downgrade_unsupported_paraphrases,
)
from services.matching.passages import build_matches, suspects_by_doc
from services.matching.verifier import verify_suspects
from services.representation.encoder import Encoder
from services.representation.shingle_index import ShingleIndex


@dataclass
class MatchResult:
    evidence: list[SentenceEvidence] = field(default_factory=list)
    matches: dict[str, list[Match]] = field(default_factory=dict)
    suspects: dict[str, list[SentenceEvidence]] = field(default_factory=dict)


def run_matching(
    queries: list[EmbeddedDoc], sources: list[EmbeddedDoc], encoder: Encoder, cfg: EngineConfig
) -> MatchResult:
    if not queries or not sources:
        return MatchResult()
    shingles = ShingleIndex()
    for e in {id(x): x for x in queries + sources}.values():
        shingles.add(e.doc)
    window_index = build_window_index(sources)

    th = cfg.model_thresholds
    cands = find_candidates(queries, sources, window_index, shingles, th.seed, cfg.lexical)
    q_by_id = {q.doc_id: q for q in queries}
    s_by_id = {s.doc_id: s for s in sources}
    evidence = collect_evidence(cands, q_by_id, s_by_id, encoder, th, cfg.lexical)
    if cfg.evidence.verify:
        verify_suspects(
            evidence,
            q_by_id,
            s_by_id,
            cfg.evidence.cross_encoder,
            cfg.evidence.cross_encoder_promote,
        )
    evidence = downgrade_isolated_paraphrases(evidence, cfg.evidence)
    evidence = apply_evidence_minimum(evidence, q_by_id, cfg.evidence)
    evidence = downgrade_unsupported_paraphrases(evidence, q_by_id, cfg.evidence)

    matches = build_matches(
        evidence,
        q_by_id,
        s_by_id,
        other_sources(evidence),
        encoder,
        cfg.evidence.passage_gap_sentences,
    )
    return MatchResult(evidence, matches, suspects_by_doc(evidence))
