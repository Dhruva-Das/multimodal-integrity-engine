"""Check that every sentence of each adapted original is verbatim source text.

For every dataset_src/originals/*.md (and dataset_src/speech/pitch_02*.md) the
header names the raw source copy and the noun substitutions. The script
re-reads the raw source, applies only footnote-marker removal and the declared
substitutions, and confirms each body sentence (headings excluded) occurs in
it, and independently checks that every number in the output occurs in the raw
source (guards against a footnote rule that eats decimals). Any sentence that is not found is printed: that would be editor-written
prose, which must not exist in a "human" sample (DESIGN.md D2).

Usage: python -I evaluation/scripts/verify_adaptations.py
Standard library only. Exit code 1 if any sentence fails.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOOTNOTE = re.compile(
    r"(?:(?<=[a-z\)\"'\u2019\u201d])|(?<=[A-Za-z\)\"'\u2019\u201d][\.,;:]))\d{1,2}(?=[\s,;:\.\)]|$)"
    r"|(?<=\d[\.,])\d{1,2}(?=\s+[A-Z])"
)
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
SENT = re.compile(r"(?<=[.!?])[\"'”’]?\s+(?=[A-Z“\"(])")
SUB = re.compile(r'"([^"]*)" -> "([^"]*)"')


def norm(t: str) -> str:
    t = t.replace("zeroemission", "zero-emission").replace("largescale", "large-scale")
    return re.sub(r"\s+", " ", t).strip()


def parse(md: Path) -> tuple[dict, str]:
    text = md.read_text(encoding="utf-8")
    _, head, body = text.split("---\n", 2)
    meta = {}
    for line in head.splitlines():
        if ": " in line:
            k, v = line.split(": ", 1)
            meta[k.strip()] = v
    return meta, body


def check(md: Path) -> int:
    meta, body = parse(md)
    raw = meta.get("raw_copy", "").split(" ")[0]
    if not raw:  # trimmed public headers: look the source up in the spec instead
        spec = json.loads((ROOT / "evaluation" / "originals_spec.json").read_text(encoding="utf-8"))
        item = next(
            (
                i
                for i in spec["originals"] + spec.get("case_sources", [])
                if i["id"] == meta.get("id")
            ),
            None,
        )
        raw = f"data_raw/sources/{item['source_slug']}.txt" if item else ""
    if not raw:
        print(f"SKIP {md.name}: no raw_copy in header")
        return 0
    raw_text = (ROOT / raw).read_text(encoding="utf-8")
    src = raw_text
    if "footnote markers" in meta.get("edits", ""):
        src = FOOTNOTE.sub("", src)
    src = norm(src)
    raw_numbers = set(NUM.findall(raw_text))
    for old, new in SUB.findall(meta.get("edits", "")):
        src = src.replace(old, new)
    src = norm(src)
    bad = 0
    total = 0
    for para in body.split("\n\n"):
        para = para.strip()
        if not para or para.startswith("#"):
            continue
        for s in SENT.split(norm(para)):
            total += 1
            if s not in src:
                bad += 1
                print(f"  NOT FOUND in {md.name}: {s[:120]}")
            # independent of the footnote rule: every number printed must exist in the raw source
            for n in NUM.findall(s):
                if n not in raw_numbers:
                    bad += 1
                    print(f"  NUMBER {n!r} not in raw source ({md.name}): {s[:100]}")
    print(
        f"{'OK  ' if not bad else 'FAIL'} {md.relative_to(ROOT)}: {total - bad}/{total} sentences verbatim in {raw}"
    )
    return bad


def main() -> int:
    files = sorted((ROOT / "dataset_src" / "originals").glob("*.md"))
    files += sorted((ROOT / "dataset_src" / "speech").glob("pitch_02*.md"))
    files += sorted((ROOT / "reference_corpus" / "case_sources").glob("*.md"))
    files += sorted((ROOT / "evaluation" / "ai_ref_domain" / "human").glob("*.md"))
    bad = sum(check(f) for f in files)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
