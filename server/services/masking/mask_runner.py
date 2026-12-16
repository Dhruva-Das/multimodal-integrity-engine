"""Apply every mask in a fixed order and set the related document flags.

Order: explicit template -> reference lists / citation lines -> attributed
quotes -> automatic template + boilerplate. All of this happens before any
matching, so masked text can never seed or inflate a match.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from config.engine_config import MaskConfig
from models.document_models import Document, Sentence
from models.enums import Flag, MaskLabel
from services.masking.citation_lines import is_citation_line
from services.masking.sentence_groups import group_sentences
from services.masking.template_detector import SharedCluster, apply_template_masks, detect_templates
from services.masking.template_file import mask_with_template


@dataclass
class MaskReport:
    clusters: list[SharedCluster] = field(default_factory=list)
    template_file_masked: int = 0


def _paragraph_key(s) -> tuple:
    loc = s.location
    return (loc.page_start, loc.paragraph_start)


def _mask_citations(doc: Document, max_paragraph_words: int = 70) -> None:
    flagged: set[tuple] = set()
    for s in doc.sentences:
        if s.mask is None and (s.section == "references" or is_citation_line(s.text)):
            s.mask = MaskLabel.BIBLIOGRAPHY
            flagged.add(_paragraph_key(s))
    # a reference entry split into fragments by the sentence splitter: mask the rest of
    # its paragraph too, as long as the paragraph is reference-sized
    words: dict[tuple, int] = {}
    for s in doc.sentences:
        words[_paragraph_key(s)] = words.get(_paragraph_key(s), 0) + s.n_words
    for s in doc.sentences:
        key = _paragraph_key(s)
        if (
            s.mask is None
            and key in flagged
            and key[1] is not None
            and words[key] <= max_paragraph_words
        ):
            s.mask = MaskLabel.BIBLIOGRAPHY


def _mask_attributed_quotes(doc: Document) -> None:
    sents = doc.sentences
    for i, s in enumerate(sents):
        if s.mask is not None or not s.quoted:
            continue
        nearby = sents[max(i - 1, 0) : i + 2]
        # attribution: an inline citation in or right next to the quote
        if any("(" in n.text and any(c.isdigit() for c in n.text) for n in nearby) or any(
            "[" in n.text for n in nearby
        ):
            s.mask = MaskLabel.QUOTED_ATTRIBUTED


def _set_flags(doc: Document, cfg: MaskConfig) -> None:
    total = doc.total_words or 1
    by_label: dict[MaskLabel, int] = {}
    for s in doc.sentences:
        if s.mask is not None:
            by_label[s.mask] = by_label.get(s.mask, 0) + s.n_words
    templ = by_label.get(MaskLabel.TEMPLATE, 0) + by_label.get(MaskLabel.BOILERPLATE, 0)
    if templ / total > cfg.template_heavy_frac:
        doc.flags.add(Flag.TEMPLATE_HEAVY)
    if by_label.get(MaskLabel.QUOTED_ATTRIBUTED, 0) / total > cfg.quote_heavy_frac:
        doc.flags.add(Flag.QUOTE_HEAVY)
    if doc.sentences and doc.assessable_words == 0:
        doc.flags.add(Flag.NO_ASSESSABLE_TEXT)


def apply_masks(
    docs: list[Document], cfg: MaskConfig, template_sentences: list[Sentence] | None = None
) -> MaskReport:
    report = MaskReport()
    active = [d for d in docs if not d.failed and d.sentences]
    report.template_file_masked = mask_with_template(active, template_sentences or [], cfg)
    for doc in active:
        _mask_citations(doc)
        _mask_attributed_quotes(doc)

    groups = group_sentences(active, cfg.group_containment)
    report.clusters = detect_templates(active, groups, cfg)
    apply_template_masks(active, report.clusters)

    for doc in active:
        _set_flags(doc, cfg)
    return report
