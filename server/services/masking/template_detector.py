"""Decide which shared passages are a common template rather than copying.

Works on sentence groups, before any matching. A shared block becomes
TEMPLATE only if it is

  * shared by enough documents  (df >= max(4, ceil(0.15 * N)), N >= 4)
  * near the start               (first 20% of words in >= 80% of members)
  * not the whole document       (< 85% of each member, >= 40 words left over)
  * the dominant shared block    (df >= 0.8 x largest non-boilerplate block df)

Blocks only merge while their documents are the same set, so a header shared
by five students and a paragraph copied by three of them stay separate: the
header is masked, the copied paragraph is still matched. Short blocks (<= 40
words) shared that widely are institutional boilerplate.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from config.engine_config import MaskConfig
from models.document_models import Document
from models.enums import Flag, MaskLabel
from services.masking.sentence_groups import SentenceGroups, _UnionFind

_PROMPT_CUES = re.compile(
    r"\?|^\s*(analy[sz]e|discuss|recommend|evaluate|explain|describe|identify|propose|assess|"
    r"consider|prepare|write|outline|justify|you are|your task)\b|\b(case|question|instructions?|"
    r"deliverables?|submission)\b",
    re.I | re.M,
)


@dataclass
class Block:
    doc_id: str
    sentence_ids: list[int]
    groups: set[int]
    members: set[str]
    words: int
    start_word: int


@dataclass
class SharedCluster:
    label: str  # TEMPLATE | BOILERPLATE | PEER
    docs: set[str]
    blocks: list[Block] = field(default_factory=list)
    preview: str = ""
    verify: bool = False
    reason: str = ""

    @property
    def df(self) -> int:
        return len(self.docs)


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _blocks_for(doc: Document, groups: SentenceGroups, eligible: set[int], cfg: MaskConfig):
    blocks: list[Block] = []
    words_before = 0
    current: Block | None = None
    gap = 0
    for s in doc.sentences:
        gid = groups.group_of.get((doc.doc_id, s.idx))
        is_shared = gid is not None and gid in eligible and s.mask is None
        if is_shared:
            members = groups.members[gid]
            if (
                current
                and gap <= 1
                and _jaccard(current.members, members) >= cfg.member_set_jaccard
            ):
                current.sentence_ids.append(s.idx)
                current.groups.add(gid)
                current.words += s.n_words
            else:
                current = Block(doc.doc_id, [s.idx], {gid}, set(members), s.n_words, words_before)
                blocks.append(current)
            gap = 0
        elif current is not None:
            gap += 1
            if gap > 1:
                current = None
        words_before += s.n_words
    return blocks


def detect_templates(
    docs: list[Document], groups: SentenceGroups, cfg: MaskConfig
) -> list[SharedCluster]:
    active = [d for d in docs if not d.failed and d.sentences]
    n = len(active)
    if n < cfg.min_docs_assessable:
        return []
    df_min = max(cfg.df_min_abs, math.ceil(cfg.df_min_frac * n))
    eligible = {g for g, members in groups.members.items() if len(members) >= df_min}
    if not eligible:
        return []

    by_id = {d.doc_id: d for d in active}
    blocks = [b for d in active for b in _blocks_for(d, groups, eligible, cfg)]

    # blocks in different documents that share sentence groups are the same passage
    uf = _UnionFind()
    owner: dict[int, int] = {}
    for i, b in enumerate(blocks):
        uf.find(i)
        for g in b.groups:
            if g in owner:
                uf.union(owner[g], i)
            else:
                owner[g] = i
    clusters: dict[int, SharedCluster] = {}
    for i, b in enumerate(blocks):
        c = clusters.setdefault(uf.find(i), SharedCluster("PEER", set()))
        c.blocks.append(b)
        c.docs.add(b.doc_id)

    for c in clusters.values():
        first = max(c.blocks, key=lambda b: b.words)
        doc = by_id[first.doc_id]
        c.preview = " ".join(doc.sentences[i].text for i in first.sentence_ids)[:300]
        if max(b.words for b in c.blocks) <= cfg.boilerplate_max_words:
            c.label = "BOILERPLATE"
            c.reason = f"short passage shared by {c.df} documents"

    reference_df = max((c.df for c in clusters.values() if c.label != "BOILERPLATE"), default=0)
    for c in clusters.values():
        if c.label == "BOILERPLATE":
            continue
        early = sum(
            1
            for b in c.blocks
            if b.start_word <= cfg.position_frac * max(by_id[b.doc_id].total_words, 1)
        )
        position_ok = early >= cfg.position_quorum * len(c.blocks)
        size_ok = all(
            b.words < cfg.max_block_frac * by_id[b.doc_id].total_words
            and by_id[b.doc_id].assessable_words - b.words >= cfg.min_unmasked_words
            for b in c.blocks
        )
        dominant = c.df >= cfg.dominance * reference_df
        if position_ok and size_ok and dominant:
            c.label = "TEMPLATE"
            c.reason = f"shared opening passage in {c.df} documents"
            c.verify = not _PROMPT_CUES.search(c.preview)
        else:
            why = [
                w
                for w, ok in (
                    ("not near the start", position_ok),
                    ("covers most of a document", size_ok),
                    ("shared by a subset only", dominant),
                )
                if not ok
            ]
            c.reason = "kept as matchable: " + ", ".join(why)
    return list(clusters.values())


def apply_template_masks(docs: list[Document], clusters: list[SharedCluster]) -> None:
    by_id = {d.doc_id: d for d in docs}
    for c in clusters:
        if c.label not in ("TEMPLATE", "BOILERPLATE"):
            continue
        label = MaskLabel.TEMPLATE if c.label == "TEMPLATE" else MaskLabel.BOILERPLATE
        for b in c.blocks:
            doc = by_id[b.doc_id]
            for i in b.sentence_ids:
                doc.sentences[i].mask = label
            if c.verify:
                doc.flags.add(Flag.VERIFY_AUTO_TEMPLATE)
