from __future__ import annotations

from dataclasses import dataclass, field

from models.document_models import Location
from models.enums import MatchLabel, SourceKind


@dataclass
class SentenceEvidence:
    """One query sentence aligned to its best counterpart in one source document."""

    query_doc: str
    query_sid: int
    source_doc: str
    source_sids: list[int]
    source_kind: SourceKind
    label: MatchLabel
    cos: float
    cos_window: float
    containment: float
    jaccard: float
    lev_ratio: float
    cross_score: float | None = None

    @property
    def strength(self) -> tuple[int, float]:
        return (self.label.rank, self.cos)


@dataclass
class Passage:
    doc_id: str
    sentence_ids: list[int]
    text: str
    location: Location


@dataclass
class Match:
    """A display passage: contiguous query sentences that all point to one source."""

    match_id: str
    query: Passage
    source: Passage
    source_kind: SourceKind
    label: MatchLabel
    words: int
    similarity_score: float
    chunk_similarity: float
    containment: float
    jaccard: float
    lev_ratio: float
    reordered: bool
    evidence: list[SentenceEvidence] = field(default_factory=list)
    reason: str = ""
    highlights_md: str = ""
    also_matches: list[str] = field(default_factory=list)
    direction: str = "undetermined"
    source_title: str | None = None
    source_url: str | None = None
