"""Make a segmented Document out of plain text (KB articles, fetched web pages)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from config.engine_config import SegmentConfig
from models.document_models import Document, Location, TextUnit
from models.enums import FileKind, Modality
from services.normalization.segmenter import segment_document


def document_from_text(doc_id: str, text: str, meta: dict, cfg: SegmentConfig) -> Document:
    units = []
    para = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        para += 1
        kind = "heading" if line.startswith("#") else "body"
        loc = Location(
            Modality.KB,
            paragraph_start=para,
            paragraph_end=para,
            heading_path=[meta.get("title", "")] if meta.get("title") else [],
        )
        units.append(TextUnit(line.lstrip("# ").strip(), loc, kind, "\n\n"))
    doc = Document(
        doc_id=doc_id,
        path=Path(meta.get("path", doc_id)),
        file_name=meta.get("title", doc_id),
        file_sha256=hashlib.sha256(text.encode()).hexdigest(),
        kind=FileKind.UNKNOWN,
        declared_ext="",
        modality=Modality.KB,
        meta={**meta, "units": units},
    )
    segment_document(doc, cfg)
    return doc
