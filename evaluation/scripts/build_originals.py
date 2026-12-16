"""Assemble the "original human" sample texts from verbatim public-domain sources.

Every original is defined in evaluation/originals_spec.json as a list of
paragraphs taken from a saved source file (data_raw/sources/<slug>.txt, made
by fetch_source_text.py). The only edits allowed are:

  * dropping whole sentences or paragraphs (trimming),
  * removing footnote markers and leading date stamps,
  * documented noun substitutions (the "subs" map, applied in order),
  * short section headings (<= 4 words, marked as editor headings).

No connective sentences are written by the editor, so the prose stays human
text (DESIGN.md D2 / §18.3). verify_adaptations.py checks this independently.

Usage:
    python -I evaluation/scripts/build_originals.py            # write files
    python -I evaluation/scripts/build_originals.py --show ID  # print numbered source sentences
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "evaluation" / "originals_spec.json"
SRC_DIR = ROOT / "data_raw" / "sources"

# CRS footnote markers: "sales,3 which", "report.6 This", "nuts1 and", "in 2019.13 In".
# Decimals ("7.8 percent", "$1.5 billion") and tokens such as "CO2" must survive.
FOOTNOTE = re.compile(
    r"(?:(?<=[a-z\)\"'’”])|(?<=[A-Za-z\)\"'’”][\.,;:]))\d{1,2}(?=[\s,;:\.\)]|$)"
    r"|(?<=\d[\.,])\d{1,2}(?=\s+[A-Z])"
)
SENT_SPLIT = re.compile(r"(?<=[.!?])[\"'”’]?\s+(?=[A-Z“\"(])")


def load_paragraphs(slug: str) -> list[str]:
    text = (SRC_DIR / f"{slug}.txt").read_text(encoding="utf-8")
    body = text.split("# ----\n", 1)[1]
    return body.split("\n\n")


def clean(p: str, strip_prefix: str | None = None, footnotes: bool = False) -> str:
    p = p.strip()
    if strip_prefix and p.startswith(strip_prefix):
        p = p[len(strip_prefix) :].lstrip()
    if footnotes:  # only CRS sources carry inline footnote numbers
        p = FOOTNOTE.sub("", p)
    p = p.replace("zeroemission", "zero-emission").replace("largescale", "large-scale")
    return re.sub(r"\s+", " ", p)


def sentences(p: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(p) if s.strip()]


def apply_subs(text: str, subs: list[list[str]]) -> str:
    for old, new in subs:
        text = text.replace(old, new)
    return text


def build_one(item: dict) -> tuple[str, int]:
    paras_src = load_paragraphs(item["source_slug"])
    out_blocks: list[str] = []
    for part in item["parts"]:
        if "heading" in part:
            out_blocks.append(f"## {part['heading']}")
            continue
        p = clean(paras_src[part["p"]], part.get("strip_prefix"), item.get("footnotes", False))
        sents = sentences(p)
        if "keep" in part:
            sents = [sents[i] for i in part["keep"]]
        if "drop" in part:
            sents = [s for i, s in enumerate(sents) if i not in set(part["drop"])]
        out_blocks.append(apply_subs(" ".join(sents), item.get("subs", [])))
    body = "\n\n".join(out_blocks)
    words = sum(len(b.split()) for b in out_blocks if not b.startswith("## "))
    return body, words


def header(item: dict, words: int) -> str:
    subs = "; ".join(f'"{a}" -> "{b}"' for a, b in item.get("subs", [])) or "none"
    lines = [
        "---",
        f"id: {item['id']}",
        f"planned_use: {item['planned_use']}",
        f"author: {'human (verbatim excerpt)' if item['id'].startswith('CS') else 'human-adapted'}",
        f"source_title: {item['source_title']}",
        f"source_publisher: {item['publisher']}",
        f"source_url: {item['url']}",
        f"source_published: {item['published']}",
        f"licence: {item['licence']}",
        f"retrieved: {item.get('retrieved', _dt.date.today().isoformat())}",
        f"raw_copy: data_raw/sources/{item['source_slug']}.txt (+ .html)",
        f"paragraphs_used: {', '.join(str(p['p']) for p in item['parts'] if 'p' in p)}",
        "edits: whole sentences/paragraphs trimmed; footnote markers and date stamps removed; "
        "section headings (## lines) added by the editor and are not source prose; "
        f"noun substitutions: {subs}",
        f"body_words: {words}",
        f"notes: {item.get('notes', '')}",
        "---",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    if len(argv) > 2 and argv[1] == "--show":
        item = next(
            i for i in spec["originals"] + spec.get("case_sources", []) if i["id"] == argv[2]
        )
        paras = load_paragraphs(item["source_slug"])
        for part in item["parts"]:
            if "p" in part:
                for j, s in enumerate(
                    sentences(
                        clean(
                            paras[part["p"]], part.get("strip_prefix"), item.get("footnotes", False)
                        )
                    )
                ):
                    print(f"[{part['p']}.{j}] ({len(s.split())}w) {s}")
        return 0
    for item in spec["originals"] + spec.get("case_sources", []):
        body, words = build_one(item)
        out = ROOT / item["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(header(item, words) + body + "\n", encoding="utf-8")
        print(f"{item['id']:>4}  {words:4d} words  -> {item['out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
