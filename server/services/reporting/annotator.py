"""Write highlighted copies of submissions (--annotate).

PDF: a highlight annotation over every matched line (we kept each line's box
during extraction), coloured by match type, with the source in the note.
DOCX: matched paragraphs are highlighted and a Word comment names the source.
A reviewer can open the copy and see the overlap without reading the report.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from models.document_models import Document
from models.enums import MatchLabel, Modality
from models.match_models import Match
from services.reporting.location_format import short_location

logger = logging.getLogger(__name__)

PDF_COLOURS = {
    MatchLabel.VERBATIM: "ff6b6b",
    MatchLabel.NEAR_VERBATIM: "ffa94d",
    MatchLabel.PARAPHRASE: "ffe066",
}


def _note(m: Match) -> str:
    src = m.source_title or m.source.doc_id
    return (
        f"{m.match_id} {m.label}: {m.words} words match {src} "
        f"{short_location(m.source.location)} (semantic {m.similarity_score:.2f})"
    )


def annotate_pdf(src: Path, matches: list[Match], out: Path) -> int:
    from pypdf import PdfReader, PdfWriter
    from pypdf.annotations import Highlight
    from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject

    writer = PdfWriter(clone_from=PdfReader(str(src)))
    added = 0
    for m in matches:
        for page, x0, y0, x1, y1 in m.query.location.bboxes:
            quad = ArrayObject([FloatObject(v) for v in (x0, y1, x1, y1, x0, y0, x1, y0)])
            annot = Highlight(
                rect=(x0, y0, x1, y1),
                quad_points=quad,
                highlight_color=PDF_COLOURS.get(m.label, "ffe066"),
            )
            annot[NameObject("/Contents")] = TextStringObject(_note(m))
            writer.add_annotation(page_number=page - 1, annotation=annot)
            added += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        writer.write(f)
    return added


def _key(text: str) -> str:
    return re.sub(r"\W+", " ", text).lower().strip()


def annotate_docx(src: Path, matches: list[Match], doc: Document, out: Path) -> int:
    import docx
    from docx.enum.text import WD_COLOR_INDEX

    colours = {
        MatchLabel.VERBATIM: WD_COLOR_INDEX.RED,
        MatchLabel.NEAR_VERBATIM: WD_COLOR_INDEX.YELLOW,
        MatchLabel.PARAPHRASE: WD_COLOR_INDEX.BRIGHT_GREEN,
    }
    word = docx.Document(str(src))
    paragraphs = [(p, _key(p.text)) for p in word.paragraphs if p.text.strip()]
    for table in word.tables:
        for cell in (c for row in table.rows for c in row.cells):
            paragraphs += [(p, _key(p.text)) for p in cell.paragraphs if p.text.strip()]

    marked = 0
    for m in matches:
        commented = False
        for sid in m.query.sentence_ids:
            probe = _key(doc.sentences[sid].text)[:60]
            for para, key in paragraphs:
                if probe and probe in key:
                    for run in para.runs:
                        run.font.highlight_color = colours.get(m.label, WD_COLOR_INDEX.YELLOW)
                    if not commented and para.runs:
                        try:
                            word.add_comment(para.runs, text=_note(m), author="integrity-engine")
                        except Exception:  # comments need python-docx >= 1.2
                            pass
                        commented = True
                    marked += 1
                    break
    out.parent.mkdir(parents=True, exist_ok=True)
    word.save(str(out))
    return marked


def write_highlighted_copy(
    doc: Document, matches: list[Match], out_dir: Path, stem: str
) -> Path | None:
    if not matches or doc.failed:
        return None
    try:
        if doc.modality is Modality.PDF:
            out = out_dir / f"{stem}.highlighted.pdf"
            annotate_pdf(doc.path, matches, out)
            return out
        if doc.modality is Modality.DOCX:
            out = out_dir / f"{stem}.highlighted.docx"
            annotate_docx(doc.path, matches, doc, out)
            return out
    except Exception:
        logger.exception("could not write a highlighted copy of %s", doc.doc_id)
    return None
