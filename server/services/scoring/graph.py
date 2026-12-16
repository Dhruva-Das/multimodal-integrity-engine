"""Batch-level structure: clusters of documents that share a lot of text."""

from __future__ import annotations

from collections import defaultdict

from config.engine_config import RiskConfig
from models.document_models import Document
from models.enums import Flag
from models.match_models import SentenceEvidence


def find_clusters(
    docs: list[Document], matrix: dict[str, dict[str, float]], cfg: RiskConfig
) -> list[list[str]]:
    """Connected components where max(M[a][b], M[b][a]) >= cluster_edge_pct."""
    adj: dict[str, set[str]] = defaultdict(set)
    for a, row in matrix.items():
        for b, pct in row.items():
            if max(pct, matrix.get(b, {}).get(a, 0.0)) >= cfg.cluster_edge_pct:
                adj[a].add(b)
                adj[b].add(a)
    seen: set[str] = set()
    clusters = []
    for d in docs:
        if d.doc_id in seen or d.doc_id not in adj:
            continue
        stack, comp = [d.doc_id], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            comp.append(x)
            stack.extend(adj[x] - seen)
        clusters.append(sorted(comp))
    by_id = {d.doc_id: d for d in docs}
    for comp in clusters:
        # a ring means members share text with each other, not just one common source:
        # one PDF copied by two different people is a hub, not a ring
        if len(comp) >= cfg.ring_min_size and all(len(adj[x] & set(comp)) >= 2 for x in comp):
            for doc_id in comp:
                by_id[doc_id].flags.add(Flag.RING_MEMBER)
    return clusters


def flag_shared_external_sources(
    docs: list[Document], ext_evidence: list[SentenceEvidence]
) -> dict:
    """Peers that copied from the same external passage: often the real explanation for a peer match."""
    users: dict[tuple[str, int], set[str]] = defaultdict(set)
    for ev in ext_evidence:
        if ev.label.counted:
            for sid in ev.source_sids:
                users[(ev.source_doc, sid)].add(ev.query_doc)
    by_id = {d.doc_id: d for d in docs}
    shared: dict[str, set[str]] = defaultdict(set)
    for (src, _), q_docs in users.items():
        if len(q_docs) > 1:
            for q in q_docs:
                by_id[q].flags.add(Flag.SHARED_EXTERNAL_SOURCE)
                shared[q] |= {src}
    return {k: sorted(v) for k, v in shared.items()}
