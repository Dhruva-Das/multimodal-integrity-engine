"""Build segmented Documents straight from text for unit tests."""

from __future__ import annotations

import random

from config.engine_config import SegmentConfig
from models.document_models import Document, Location, TextUnit
from models.enums import FileKind, Modality, PageSource
from services.normalization.segmenter import segment_document

VOCAB = (
    "riders demand pricing margin warehouse cities delivery basket loyalty inventory fleet "
    "electric cost revenue growth market share supplier logistics customer retention app "
    "discount freshness dairy grocery route density shift wage subsidy funding investor "
    "competition rival brand trust weather festival season forecast stock waste cold chain"
).split()


def make_doc(doc_id: str, text: str, modality: Modality = Modality.DOCX) -> Document:
    units = []
    for i, para in enumerate(p for p in text.split("\n\n") if p.strip()):
        loc = Location(
            modality,
            page_start=1,
            page_end=1,
            page_source=PageSource.EXPLICIT,
            paragraph_start=i + 1,
            paragraph_end=i + 1,
        )
        units.append(TextUnit(para.strip(), loc, "body", "\n\n"))
    doc = Document(
        doc_id,
        None,
        doc_id,
        doc_id,
        FileKind.DOCX,
        ".docx",
        modality=modality,
        meta={"units": units},
    )
    segment_document(doc, SegmentConfig())
    return doc


def original_text(seed: int, sentences: int = 12) -> str:
    """Distinct, unrelated filler prose so independent docs don't match each other."""
    rnd = random.Random(seed)
    out = []
    for i in range(sentences):
        words = rnd.sample(VOCAB, 11)
        out.append(f"Point {seed}-{i} notes that {' '.join(words)} matter here.")
    return " ".join(out)


HEADER = (
    "Case: GreenCart is a quick commerce start-up that delivers groceries in fifteen minutes. "
    "It operates twelve dark stores across three tier-2 cities in central India. "
    "Order volumes grew quickly but contribution margins remain negative after discounts. "
    "The founders must decide whether to expand to new cities or deepen existing ones. "
    "Analyse the unit economics of a single dark store using the data in the exhibit. "
    "Recommend a strategy for the next eighteen months and justify it with evidence. "
    "Discuss the main risks of your recommendation and how they could be mitigated. "
    "Your answer should not exceed fifteen hundred words excluding exhibits and references. "
    "Teams must cite every external source they rely on in their analysis. "
    "Submissions are judged on insight, rigour, clarity and the feasibility of the plan."
)
CITATIONS = (
    "Kumar, R. (2021). Dark stores and urban retail in India. Journal of Retail Studies, 14(2).\n\n"
    "Mehta, S. and Rao, P. (2022). Unit economics of quick commerce. Retail Insights Report.\n\n"
    "Singh, A. et al. (2023). Last-mile delivery in tier-2 cities. Proceedings of LogiCon."
)
