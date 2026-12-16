"""Turn a document's extracted units into sentences with locations.

After this step every sentence knows its display text, its match text, its
character span and where it came from (page/paragraph/lines or timestamps).
"""

from __future__ import annotations

from config.engine_config import SegmentConfig
from models.document_models import Document, Location, Sentence
from models.enums import Modality
from services.normalization.document_assembler import assemble
from services.normalization.match_text import normalize_for_matching
from services.normalization.section_tagger import tag_quotes, tag_references
from services.normalization.sentence_splitter import (
    pause_breaks,
    split_sentences,
    transcript_needs_pause_split,
)


def segment_document(doc: Document, cfg: SegmentConfig, quote_min_chars: int = 40) -> None:
    units = doc.meta.pop("units", None) or []
    if doc.failed or not units:
        return
    if doc.modality is Modality.AUDIO and transcript_needs_pause_split(units):
        pause_breaks(units)

    assembled = assemble(units)
    doc.text = assembled.text
    doc.meta["assembled"] = assembled

    sentences: list[Sentence] = []
    for start, end in split_sentences(
        assembled.text, cfg.sentence_max_words, cfg.sentence_min_words
    ):
        text = assembled.text[start:end]
        loc = assembled.location(start, end) or Location(doc.modality or Modality.PDF)
        kinds = {assembled.units[i].kind for i in assembled.units_in(start, end)}
        kind = next(
            (k for k in ("table", "list", "footnote", "textbox", "heading") if k in kinds), "body"
        )
        sentences.append(
            Sentence(
                idx=len(sentences),
                doc_id=doc.doc_id,
                text=text,
                match_text=normalize_for_matching(text),
                char_start=start,
                char_end=end,
                location=loc,
                n_words=len(text.split()),
                kind=kind,
            )
        )
    tag_references(sentences, assembled.text)
    tag_quotes(sentences, quote_min_chars)
    doc.sentences = sentences
