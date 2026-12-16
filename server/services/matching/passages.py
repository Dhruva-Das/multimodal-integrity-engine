"""Group sentence evidence into display passages (what a reviewer reads).

Counted sentences of one query document that point to the same source and sit
next to each other (gap of at most one sentence) become one passage. The
source side is the union of their counterparts; if those come in a different
order the passage is tagged as reordered.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np

from models.document_models import Document, Location, Sentence
from models.enums import MatchLabel
from models.match_models import Match, Passage, SentenceEvidence
from services.matching.corpus import EmbeddedDoc
from services.representation.chunker import chunk_of_sentence
from services.representation.encoder import Encoder
from utils.text_metrics import containment, jaccard, lev_ratio, word_ngrams, words

PASSAGE_EMBED_MAX_WORDS = 180  # ~ MiniLM's 256 word-piece limit


def _join(sents: list[Sentence], ids: list[int]) -> str:
    parts, prev = [], None
    for i in ids:
        if prev is not None and i != prev + 1:
            parts.append("…")
        parts.append(sents[i].text)
        prev = i
    return " ".join(parts)


def _location(sents: list[Sentence], ids: list[int]) -> Location:
    first, last = sents[ids[0]].location, sents[ids[-1]].location
    loc = first.merge(last) if len(ids) > 1 else first
    loc.bboxes = [b for i in ids for b in sents[i].location.bboxes]
    return loc


def _groups(evs: list[SentenceEvidence], gap: int) -> list[list[SentenceEvidence]]:
    groups: list[list[SentenceEvidence]] = []
    for ev in sorted(evs, key=lambda e: e.query_sid):
        if groups and ev.query_sid - groups[-1][-1].query_sid <= gap + 1:
            groups[-1].append(ev)
        else:
            groups.append([ev])
    return groups


def _chunk_similarity(q: EmbeddedDoc, s: EmbeddedDoc, q_ids: list[int], s_ids: list[int]) -> float:
    if not len(q.chunk_vecs) or not len(s.chunk_vecs):
        return 0.0
    qc = {c for i in q_ids for c in chunk_of_sentence(q.doc).get(i, [])}
    sc = {c for i in s_ids for c in chunk_of_sentence(s.doc).get(i, [])}
    if not qc or not sc:
        return 0.0
    sims = q.chunk_vecs[sorted(qc)] @ s.chunk_vecs[sorted(sc)].T
    return float(np.max(sims))


def build_matches(
    evidence: list[SentenceEvidence],
    queries: dict[str, EmbeddedDoc],
    sources: dict[str, EmbeddedDoc],
    also: dict[tuple[str, int], set[str]],
    encoder: Encoder,
    gap: int = 1,
) -> dict[str, list[Match]]:
    by_pair: dict[tuple[str, str], list[SentenceEvidence]] = defaultdict(list)
    for ev in evidence:
        if ev.label.counted:
            by_pair[(ev.query_doc, ev.source_doc)].append(ev)

    out: dict[str, list[Match]] = defaultdict(list)
    for (q_id, src_id), evs in by_pair.items():
        q, src = queries[q_id], sources[src_id]
        qs, ss = q.doc.sentences, src.doc.sentences
        for group in _groups(evs, gap):
            q_ids = [e.query_sid for e in group]
            s_order = [i for e in group for i in e.source_sids]
            s_ids = sorted(set(s_order))
            reordered = any(b < a for a, b in zip(s_order, s_order[1:], strict=False))
            q_text, s_text = _join(qs, q_ids), _join(ss, s_ids)
            n_words = sum(qs[i].n_words for i in q_ids)

            if (
                n_words <= PASSAGE_EMBED_MAX_WORDS
                and sum(ss[i].n_words for i in s_ids) <= PASSAGE_EMBED_MAX_WORDS
            ):
                v = encoder.encode([q_text, s_text])
                sim = float(v[0] @ v[1])
            else:
                sim = float(
                    np.average(
                        [e.cos for e in group], weights=[qs[e.query_sid].n_words for e in group]
                    )
                )

            q_match = " ".join(qs[i].match_text for i in q_ids)
            s_match = " ".join(ss[i].match_text for i in s_ids)
            label_words = Counter()
            for e in group:
                label_words[e.label] += qs[e.query_sid].n_words
            label = max(label_words, key=lambda lb: (label_words[lb], lb.rank))

            others = set().union(*(also.get((q_id, i), set()) for i in q_ids)) - {src_id}
            out[q_id].append(
                Match(
                    match_id="",
                    query=Passage(q_id, q_ids, q_text, _location(qs, q_ids)),
                    source=Passage(src_id, s_ids, s_text, _location(ss, s_ids)),
                    source_kind=group[0].source_kind,
                    label=label,
                    words=n_words,
                    similarity_score=round(sim, 4),
                    chunk_similarity=round(_chunk_similarity(q, src, q_ids, s_ids), 4),
                    containment=round(
                        containment(
                            word_ngrams(q_match.split(), 3), word_ngrams(s_match.split(), 3)
                        ),
                        4,
                    ),
                    jaccard=round(jaccard(set(words(q_match)), set(words(s_match))), 4),
                    lev_ratio=round(lev_ratio(q_match, s_match), 4),
                    reordered=reordered,
                    evidence=group,
                    also_matches=sorted(others),
                    source_title=src.title,
                    source_url=src.url,
                )
            )

    for q_id, matches in out.items():
        matches.sort(key=lambda m: (-m.words * m.similarity_score, m.query.sentence_ids[0]))
        for n, m in enumerate(matches, start=1):
            m.match_id = f"M-{q_id}-{n:02d}"
    return dict(out)


def suspects_by_doc(evidence: list[SentenceEvidence]) -> dict[str, list[SentenceEvidence]]:
    out: dict[str, list[SentenceEvidence]] = defaultdict(list)
    for ev in evidence:
        if ev.label is MatchLabel.PARAPHRASE_SUSPECT:
            out[ev.query_doc].append(ev)
    return dict(out)


def passage_words(doc: Document, ids: list[int]) -> int:
    return sum(doc.sentences[i].n_words for i in ids)
