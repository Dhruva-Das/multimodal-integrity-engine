"""Group near-identical sentences across documents.

Two sentences join a group when, in both directions, at least 60% of one's
word 3-grams occur in the other (so a lightly edited copy still groups).
An inverted index on 3-grams keeps this from being all-pairs.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from models.document_models import Document
from utils.text_metrics import containment, word_ngrams

SentKey = tuple[str, int]  # (doc_id, sentence idx)


class _UnionFind:
    def __init__(self):
        self.parent: dict = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


@dataclass
class SentenceGroups:
    group_of: dict[SentKey, int]
    members: dict[int, set[str]]  # group id -> docs containing it

    def df(self, key: SentKey) -> int:
        g = self.group_of.get(key)
        return len(self.members[g]) if g is not None else 1


def group_sentences(docs: list[Document], min_containment: float = 0.6) -> SentenceGroups:
    grams: dict[SentKey, set] = {}
    index: dict[tuple, list[SentKey]] = defaultdict(list)
    for doc in docs:
        for s in doc.sentences:
            if s.mask is not None:
                continue
            tokens = s.match_text.split()
            if len(tokens) < 4:
                continue
            g = word_ngrams(tokens, 3)
            key = (doc.doc_id, s.idx)
            grams[key] = g
            for gram in g:
                index[gram].append(key)

    uf = _UnionFind()
    checked: set[tuple[SentKey, SentKey]] = set()
    for key, g in grams.items():
        counts: dict[SentKey, int] = defaultdict(int)
        for gram in g:
            postings = index[gram]
            if len(postings) > 500:  # extremely common phrase, not informative
                continue
            for other in postings:
                if other[0] != key[0]:
                    counts[other] += 1
        need = max(2, int(0.3 * len(g)))
        for other, shared in counts.items():
            if shared < need:
                continue
            pair = (key, other) if key < other else (other, key)
            if pair in checked:
                continue
            checked.add(pair)
            og = grams[other]
            if min(containment(g, og), containment(og, g)) >= min_containment:
                uf.union(key, other)

    group_of: dict[SentKey, int] = {}
    members: dict[int, set[str]] = defaultdict(set)
    roots: dict = {}
    for key in grams:
        root = uf.find(key)
        gid = roots.setdefault(root, len(roots))
        group_of[key] = gid
        members[gid].add(key[0])
    return SentenceGroups(group_of, dict(members))
