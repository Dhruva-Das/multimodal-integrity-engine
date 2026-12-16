"""Contamination check: shared word 5-grams between dataset texts and the reference corpus.

Compares every pair among
  dataset_src/originals/*.md, dataset_src/speech/*.md, dataset_src/llm/*.md,
  dataset_src/*.md written by the human (case_prompt, sub_08_paraphrase, sub_11_kb_paraphrase, if present),
  reference_corpus/case_sources/*.md and reference_corpus/wikipedia/*.txt
and prints every pair that shares at least one word 5-gram (headers stripped,
lower-cased, punctuation removed). Planned overlaps are listed separately:
  * original B  <-> pitch_01 script (R6, by design)
  * the sub_08 paraphrase <-> original D only for names/numbers (should be ~0)
Anything else means two "independent" texts share wording, which would create
unplanned matches in the graded run.

Usage: python -I evaluation/scripts/check_overlap.py [--n 5] [--min-run 10] [--verbose]

A pair is UNPLANNED when it shares a run of >= --min-run tokens; shorter shared runs
(stock phrases such as 'during the COVID-19 pandemic') are 'minor' and hidden unless --verbose.
Standard library only. Exit code 1 if an unplanned overlap is found.
"""

from __future__ import annotations

import argparse
import itertools
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOK = re.compile(r"[a-z0-9]+")
PLANNED = {frozenset({"originals/B_perishables_supply_chain.md", "speech/pitch_01_script.md"})}
HUMAN_FILES = ["case_prompt.md", "sub_08_paraphrase.md", "sub_11_kb_paraphrase.md"]


def body(path: Path) -> str:
    t = path.read_text(encoding="utf-8")
    if path.suffix == ".txt" and "=" * 72 in t:
        return t.split("=" * 72 + "\n", 1)[1]
    if t.startswith("---\n"):
        return t.split("---\n", 2)[2]
    return t


def tokens(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    return TOK.findall(" ".join(lines).lower())


def grams(toks: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def longest_run(toks_a: list[str], gb: set, n: int) -> int:
    """Length in tokens of the longest stretch of a whose n-grams all occur in b."""
    best = run = 0
    for i in range(len(toks_a) - n + 1):
        run = run + 1 if tuple(toks_a[i : i + n]) in gb else 0
        best = max(best, run)
    return best + n - 1 if best else 0


def collect() -> dict[str, Path]:
    files: dict[str, Path] = {}
    ds = ROOT / "dataset_src"
    for sub in ("originals", "speech", "llm"):
        for p in sorted((ds / sub).glob("*.md")):
            files[f"{sub}/{p.name}"] = p
    for name in HUMAN_FILES:
        if (ds / name).exists():
            files[name] = ds / name
    for p in sorted((ROOT / "reference_corpus" / "case_sources").glob("*.md")):
        files[f"case_sources/{p.name}"] = p
    for p in sorted((ROOT / "reference_corpus" / "wikipedia").glob("*.txt")):
        files[f"wikipedia/{p.name}"] = p
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument(
        "--min-run",
        type=int,
        default=10,
        help="longest shared token run that counts as an unplanned overlap (default 10; multi-word names such as 'the Ports of Los Angeles and Long Beach' are 8)",
    )
    ap.add_argument("--verbose", action="store_true", help="also list minor stock-phrase overlaps")
    args = ap.parse_args()
    files = collect()
    toks = {k: tokens(body(p)) for k, p in files.items()}
    g = {k: grams(v, args.n) for k, v in toks.items()}
    unplanned = 0
    print(f"{len(files)} texts, word {args.n}-grams")
    for a, b in itertools.combinations(files, 2):
        if a.startswith("wikipedia/") and b.startswith("wikipedia/"):
            continue  # Wikipedia articles quote each other; irrelevant for the graded set
        shared = g[a] & g[b]
        if not shared:
            continue
        run = longest_run(toks[a], g[b], args.n)
        if frozenset({a, b}) in PLANNED:
            tag = "planned  "
        elif run >= args.min_run:
            tag = "UNPLANNED"
            unplanned += 1
        else:
            tag = "minor    "  # stock phrases such as "during the covid 19 pandemic"
            if not args.verbose:
                continue
        ex = " | ".join(" ".join(x) for x in list(shared)[:3])
        print(
            f"{tag} {len(shared):4d} shared, longest run {run:3d} tokens  {a}  <->  {b}   e.g. {ex}"
        )
    print(f"unplanned overlapping pairs: {unplanned}")
    return 1 if unplanned else 0


if __name__ == "__main__":
    sys.exit(main())
