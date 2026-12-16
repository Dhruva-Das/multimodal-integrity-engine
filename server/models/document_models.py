"""Internal data structures passed between pipeline stages.

These are plain dataclasses on purpose: stages mutate them (masks, flags) and
there can be thousands of sentences, so pydantic validation would only add cost.
The report/API schemas in report_models.py are pydantic.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from models.enums import (
    DocStatus,
    FileKind,
    Flag,
    IssueCode,
    MaskLabel,
    Modality,
    PageSource,
    Severity,
)


@dataclass
class Issue:
    code: IssueCode
    severity: Severity
    message: str
    stage: str
    hint: str | None = None

    def as_dict(self) -> dict:
        out = {"code": str(self.code), "severity": str(self.severity), "message": self.message}
        if self.hint:
            out["hint"] = self.hint
        return out


@dataclass
class Location:
    """Where a piece of text came from. Fields that don't apply stay None."""

    modality: Modality
    page_start: int | None = None
    page_end: int | None = None
    page_source: PageSource | None = None
    paragraph_start: int | None = None  # DOCX paragraph, or PDF text block on the page
    paragraph_end: int | None = None
    line_start: int | None = None  # PDF only, line number on page_start
    line_end: int | None = None  # PDF only, line number on page_end
    heading_path: list[str] = field(default_factory=list)
    t_start: float | None = None  # seconds, audio only
    t_end: float | None = None
    bboxes: list[tuple[int, float, float, float, float]] = field(default_factory=list)

    def merge(self, other: Location) -> Location:
        """Span from the start of self to the end of other (other comes later)."""

        def first(a, b):
            return a if a is not None else b

        return replace(
            self,
            page_start=first(self.page_start, other.page_start),
            page_end=first(other.page_end, self.page_end),
            paragraph_start=first(self.paragraph_start, other.paragraph_start),
            paragraph_end=first(other.paragraph_end, self.paragraph_end),
            line_start=first(self.line_start, other.line_start),
            line_end=first(other.line_end, self.line_end),
            t_start=first(self.t_start, other.t_start),
            t_end=first(other.t_end, self.t_end),
            heading_path=self.heading_path or other.heading_path,
            bboxes=self.bboxes + other.bboxes,
        )


@dataclass
class TextUnit:
    """Smallest piece an extractor emits: a PDF line, a DOCX paragraph, an ASR word."""

    text: str
    location: Location
    kind: str = "body"  # body | heading | table | list | footnote | textbox
    break_after: str = " "  # what joins this unit to the next one ("\n\n" ends a paragraph)


@dataclass
class ExtractionResult:
    units: list[TextUnit] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    extractor: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def failed(self) -> bool:
        return any(i.severity is Severity.ERROR for i in self.issues)


@dataclass
class Sentence:
    idx: int
    doc_id: str
    text: str
    match_text: str
    char_start: int
    char_end: int
    location: Location
    n_words: int
    kind: str = "body"
    section: str = "body"  # body | references
    quoted: bool = False
    mask: MaskLabel | None = None

    @property
    def assessable(self) -> bool:
        return self.mask is None


@dataclass
class Window:
    idx: int
    doc_id: str
    sentence_ids: list[int]
    text: str


@dataclass
class Chunk:
    idx: int
    doc_id: str
    sentence_ids: list[int]
    text: str
    n_tokens: int


@dataclass
class Document:
    doc_id: str  # path relative to the input folder
    path: Path
    file_name: str
    file_sha256: str
    kind: FileKind
    declared_ext: str
    status: DocStatus = DocStatus.OK
    issues: list[Issue] = field(default_factory=list)
    flags: set[Flag] = field(default_factory=set)
    modality: Modality | None = None
    text: str = ""
    sentences: list[Sentence] = field(default_factory=list)
    windows: list[Window] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    submitter_id: str | None = None

    def add_issue(self, issue: Issue) -> None:
        self.issues.append(issue)
        if issue.severity is Severity.ERROR:
            self.status = DocStatus.FAILED

    @property
    def failed(self) -> bool:
        return self.status is DocStatus.FAILED

    @property
    def total_words(self) -> int:
        return sum(s.n_words for s in self.sentences)

    @property
    def assessable_words(self) -> int:
        return sum(s.n_words for s in self.sentences if s.assessable)
