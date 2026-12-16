"""Pick the text the AI detector should look at.

Only the student's own prose: masked template/boilerplate, quotes, references,
table cells and short list fragments are left out. Formulaic or copied text
would otherwise push the score around for reasons that have nothing to do
with who wrote the answer.
"""

from __future__ import annotations

from models.document_models import Document


def assessable_prose(doc: Document, min_list_words: int = 4) -> str:
    parts = []
    for s in doc.sentences:
        if not s.assessable or s.quoted or s.section == "references":
            continue
        if s.kind in ("table", "heading"):
            continue
        if s.kind == "list" and s.n_words < min_list_words:
            continue
        parts.append(s.text)
    return " ".join(parts)
