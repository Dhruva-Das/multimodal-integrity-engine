"""Credit each query sentence to one best source, for coverage percentages.

The pair matrix uses all evidence (so every source keeps its edge and copying
rings stay visible); document percentages credit a sentence only once.
"""

from __future__ import annotations

from collections import defaultdict

from models.match_models import SentenceEvidence


def best_source_per_sentence(
    evidence: list[SentenceEvidence],
) -> dict[tuple[str, int], SentenceEvidence]:
    best: dict[tuple[str, int], SentenceEvidence] = {}
    for ev in evidence:
        if not ev.label.counted:
            continue
        key = (ev.query_doc, ev.query_sid)
        if key not in best or ev.strength > best[key].strength:
            best[key] = ev
    return best


def other_sources(evidence: list[SentenceEvidence]) -> dict[tuple[str, int], set[str]]:
    out: dict[tuple[str, int], set[str]] = defaultdict(set)
    for ev in evidence:
        if ev.label.counted:
            out[(ev.query_doc, ev.query_sid)].add(ev.source_doc)
    return out
