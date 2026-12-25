"""Per-sentence evidence: best counterpart of each query sentence in each source.

The counterpart can be one source sentence or two adjacent ones (sentences get
split or merged when people paraphrase). Order is ignored on purpose, so a
paraphrase with shuffled sentences still lines up sentence by sentence.
"""

from __future__ import annotations

import numpy as np

from config.engine_config import EvidenceConfig, LexicalConfig, ModelThresholds
from models.enums import MatchLabel, Modality, SourceKind
from models.match_models import SentenceEvidence
from services.matching.candidates import CandidateMap
from services.matching.corpus import EmbeddedDoc
from services.matching.labeler import label_pair
from services.representation.encoder import Encoder
from utils.text_metrics import char_ngrams, containment, jaccard, lev_ratio, word_ngrams, words


def _lexical(a: str, b: str, audio: bool) -> tuple[float, float, float]:
    ta, tb = a.split(), b.split()
    cont = containment(word_ngrams(ta, 3), word_ngrams(tb, 3))
    if audio:
        # ASR spelling noise breaks word n-grams; char 5-grams survive it
        cont = max(cont, containment(char_ngrams(a), char_ngrams(b)) - 0.05)
    return cont, jaccard(set(words(a)), set(words(b))), lev_ratio(a, b)


def _neighbour_pairs(src: EmbeddedDoc, t: int) -> list[tuple[int, int]]:
    sents = src.doc.sentences
    return [
        p
        for p in ((t - 1, t), (t, t + 1))
        if p[0] >= 0 and p[1] < len(sents) and sents[p[0]].assessable and sents[p[1]].assessable
    ]


def collect_evidence(
    candidates: CandidateMap,
    queries: dict[str, EmbeddedDoc],
    sources: dict[str, EmbeddedDoc],
    encoder: Encoder,
    th: ModelThresholds,
    lex: LexicalConfig,
) -> list[SentenceEvidence]:
    # pass 1: best single counterpart from the precomputed sentence vectors
    rows = []
    pair_texts: dict[str, None] = {}
    for (q_id, sid, src_id), cand in candidates.items():
        q, src = queries[q_id], sources[src_id]
        if not q.doc.sentences[sid].assessable:
            continue
        options = [t for t in sorted(cand.counterparts) if src.doc.sentences[t].assessable]
        if not options:
            continue
        qv = q.sent_vecs[sid]
        sims = src.sent_vecs[options] @ qv
        best = int(np.argmax(sims))
        best_t, best_cos = options[best], float(sims[best])
        # a joined neighbour only matters when the single sentence is borderline
        pairs = []
        if th.suspect - 0.15 <= best_cos < th.sent_paraphrase + 0.05:
            pairs = _neighbour_pairs(src, best_t)
            for p in pairs:
                pair_texts[" ".join(src.doc.sentences[i].text for i in p)] = None
        rows.append((q_id, sid, src_id, cand, best_t, best_cos, pairs))

    # one batched encode for every neighbour pair we need
    texts = list(pair_texts)
    pair_vecs = dict(zip(texts, encoder.encode(texts), strict=True)) if texts else {}

    # pass 2: pick the counterpart, compute lexical overlap, label
    out: list[SentenceEvidence] = []
    for q_id, sid, src_id, cand, best_t, best_cos, pairs in rows:
        q, src = queries[q_id], sources[src_id]
        qv = q.sent_vecs[sid]
        best_ids = [best_t]
        for p in pairs:
            cos = float(qv @ pair_vecs[" ".join(src.doc.sentences[i].text for i in p)])
            if cos > best_cos + 0.02:
                best_ids, best_cos = list(p), cos

        sent = q.doc.sentences[sid]
        audio = Modality.AUDIO in (q.doc.modality, src.doc.modality)
        counterpart_text = " ".join(src.doc.sentences[i].match_text for i in best_ids)
        cont, jac, lev = _lexical(sent.match_text, counterpart_text, audio)
        label = label_pair(best_cos, cand.cos_window, cont, lev, th, lex, sent.n_words)
        if label is None:
            continue
        out.append(
            SentenceEvidence(
                query_doc=q_id,
                query_sid=sid,
                source_doc=src_id,
                source_sids=best_ids,
                source_kind=SourceKind.EXTERNAL if src.external else SourceKind.PEER,
                label=label,
                cos=round(best_cos, 4),
                cos_window=round(cand.cos_window, 4),
                containment=round(cont, 4),
                jaccard=round(jac, 4),
                lev_ratio=round(lev, 4),
            )
        )
    return out


def downgrade_isolated_paraphrases(
    evidence: list[SentenceEvidence], cfg: EvidenceConfig
) -> list[SentenceEvidence]:
    """A lone paraphrased sentence is weak evidence; real paraphrase copying runs
    over neighbouring sentences. Isolated ones become suspects unless very close.

    "Neighbouring" holds on both sides: the supporting sentence must sit next to
    this one in the query and its counterpart must sit near ours in the source.
    Sentences may be shuffled within a passage, so the source side gets a window
    rather than strict adjacency."""
    counted = {
        (e.query_doc, e.source_doc, e.query_sid): e.source_sids for e in evidence if e.label.counted
    }
    gap = cfg.passage_gap_sentences + 1
    window = cfg.paraphrase_source_window

    def near_in_source(mine: list[int], theirs: list[int]) -> bool:
        return min(abs(a - b) for a in mine for b in theirs) <= window

    for e in evidence:
        if e.label is not MatchLabel.PARAPHRASE or e.cos >= cfg.isolated_paraphrase_min_cos:
            continue
        if e.cross_score is not None and e.cross_score >= cfg.cross_encoder_promote:
            continue  # confirmed by the cross-encoder
        neighbours = any(
            near_in_source(e.source_sids, counted[key])
            for d in range(-gap, gap + 1)
            if d and (key := (e.query_doc, e.source_doc, e.query_sid + d)) in counted
        )
        if not neighbours:
            e.label = MatchLabel.PARAPHRASE_SUSPECT
    return evidence


def downgrade_unsupported_paraphrases(
    evidence: list[SentenceEvidence], queries: dict[str, EmbeddedDoc], cfg: EvidenceConfig
) -> list[SentenceEvidence]:
    """Same meaning in different words is expected when people answer the same question.

    A document pair keeps its paraphrase matches only if at least one of its sentences
    shares wording too, or if they cover most of the submission (a full rewrite).
    The others stay in the report as suspects for a reviewer."""
    wording: dict[tuple[str, str], float] = {}
    covered: dict[tuple[str, str], int] = {}
    for e in evidence:
        pair = (e.query_doc, e.source_doc)
        wording[pair] = max(wording.get(pair, 0.0), e.containment)
        if e.label.counted:
            n_words = queries[e.query_doc].doc.sentences[e.query_sid].n_words
            covered[pair] = covered.get(pair, 0) + n_words
    for e in evidence:
        external = e.source_kind is SourceKind.EXTERNAL
        need = cfg.min_shared_wording_external if external else cfg.min_shared_wording_peer
        pair = (e.query_doc, e.source_doc)
        if e.label is not MatchLabel.PARAPHRASE or wording[pair] >= need:
            continue
        if covered[pair] < cfg.full_rewrite_coverage * queries[e.query_doc].doc.assessable_words:
            e.label = MatchLabel.PARAPHRASE_SUSPECT
    return evidence


def apply_evidence_minimum(
    evidence: list[SentenceEvidence], queries: dict[str, EmbeddedDoc], cfg: EvidenceConfig
) -> list[SentenceEvidence]:
    """Drop document pairs whose only overlap is an incidental sentence or two."""
    by_pair: dict[tuple[str, str], list[SentenceEvidence]] = {}
    for ev in evidence:
        by_pair.setdefault((ev.query_doc, ev.source_doc), []).append(ev)
    kept = []
    for (q_id, _), evs in by_pair.items():
        sents = queries[q_id].doc.sentences
        counted = [e for e in evs if e.label.counted]
        words_counted = sum(sents[e.query_sid].n_words for e in counted)
        # short documents (a 10-second clip) can't reach the absolute minimum, so it
        # scales down to most of what they contain, never below 8 words
        doc_words = queries[q_id].doc.assessable_words
        need_pair = max(8, min(cfg.min_pair_words, int(0.6 * doc_words)))
        need_single = max(8, min(cfg.min_single_verbatim_words, int(0.6 * doc_words)))
        long_verbatim = any(
            e.label is MatchLabel.VERBATIM and sents[e.query_sid].n_words >= need_single
            for e in counted
        )
        if words_counted >= need_pair or long_verbatim:
            kept.extend(evs)
    return kept
