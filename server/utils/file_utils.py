import json
import re
from pathlib import Path

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def report_stem(doc_id: str) -> str:
    """Report file name for a document id, keeping the extension.

    'sub_01.pdf' -> 'sub_01.pdf', 'team a/pitch.mp4' -> 'team_a__pitch.mp4', so
    x.pdf and x.docx never collide and nested folders stay distinguishable.
    """
    parts = [_UNSAFE.sub("_", p).strip("_") or "_" for p in Path(doc_id).parts]
    return "__".join(parts)


def write_json(path: Path, data, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=indent, ensure_ascii=False) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
