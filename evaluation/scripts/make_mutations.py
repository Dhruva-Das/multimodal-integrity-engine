"""Create labelled synthetic plagiarism pairs from reference-corpus paragraphs.

Reads paragraphs (40-160 words) from reference_corpus/wikipedia/*.txt and
reference_corpus/case_sources/*.md, applies deterministic mutations and writes
data_raw/calibration/mutations.jsonl with fields
  {a, b, label, type, source, a_words, b_words}
label = 1 means b is derived from a (copied / edited / reordered);
label = 0 means b is an unrelated paragraph (hard negatives come from another
document with the highest content-word overlap, i.e. same topic, different text).

Mutation types (positives): verbatim, partial_copy, deletion, sentence_shuffle,
number_to_words, synonym_swap, light_paraphrase (synonyms + shuffle + deletion).
Negatives: hard_negative_same_topic, random_negative.

Usage: python -I evaluation/scripts/make_mutations.py [--per-type 30] [--seed 2026]
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data_raw" / "calibration" / "mutations.jsonl"
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"(])")
WORD = re.compile(r"[A-Za-z]+")
STOP = set(
    """a an the and or but of to in on at for from by with as is are was were be been being this that
these those it its which who whom whose their there they them he she his her we our you your not no can
could may might will would shall should do does did has have had than then so such also into over under
about after before more most other some any each many much very""".split()
)

# Small built-in synonym table (business / logistics register). Both directions are used.
SYNONYMS = {
    "increase": "rise",
    "increased": "rose",
    "increases": "rises",
    "decrease": "decline",
    "decreased": "declined",
    "large": "big",
    "small": "little",
    "rapid": "fast",
    "rapidly": "quickly",
    "significant": "considerable",
    "significantly": "considerably",
    "company": "firm",
    "companies": "firms",
    "customer": "client",
    "customers": "clients",
    "buy": "purchase",
    "bought": "purchased",
    "sell": "market",
    "goods": "products",
    "help": "assist",
    "use": "utilise",
    "used": "utilised",
    "uses": "utilises",
    "begin": "start",
    "began": "started",
    "show": "indicate",
    "shows": "indicates",
    "important": "crucial",
    "growth": "expansion",
    "grow": "expand",
    "grew": "expanded",
    "cost": "expense",
    "costs": "expenses",
    "price": "rate",
    "demand": "appetite",
    "market": "marketplace",
    "delivery": "dispatch",
    "deliveries": "dispatches",
    "store": "shop",
    "stores": "shops",
    "city": "town",
    "cities": "towns",
    "often": "frequently",
    "however": "nevertheless",
    "because": "since",
    "about": "roughly",
    "approximately": "roughly",
    "many": "numerous",
    "people": "individuals",
    "provide": "offer",
    "provides": "offers",
    "provided": "offered",
    "require": "need",
    "requires": "needs",
    "required": "needed",
    "vehicle": "automobile",
    "vehicles": "automobiles",
    "fast": "quick",
    "quickly": "swiftly",
    "main": "principal",
    "typically": "usually",
    "common": "widespread",
    "build": "construct",
    "built": "constructed",
    "areas": "regions",
    "area": "region",
    "allow": "permit",
    "allows": "permits",
    "allowed": "permitted",
    "reduce": "cut",
    "reduced": "cut",
    "problem": "issue",
    "problems": "issues",
    "change": "shift",
    "changes": "shifts",
    "changed": "shifted",
    "online": "web-based",
    "service": "offering",
    "services": "offerings",
    "worker": "employee",
    "workers": "employees",
    "major": "leading",
    "global": "worldwide",
    "country": "nation",
    "countries": "nations",
    "estimated": "projected",
    "several": "various",
    "need": "requirement",
}
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    if n < 1000:
        rest = n % 100
        return ONES[n // 100] + " hundred" + ("" if rest == 0 else " and " + num_words(rest))
    if n < 10000:
        rest = n % 1000
        return num_words(n // 1000) + " thousand" + ("" if rest == 0 else " " + num_words(rest))
    return str(n)


def numbers_to_words(text: str) -> str:
    text = re.sub(r"\b(\d{1,4})\s?%", lambda m: num_words(int(m.group(1))) + " percent", text)

    # leave years (1900-2099) and decimals alone; convert other integers < 10000
    def repl(m: re.Match) -> str:
        n = int(m.group(0))
        return m.group(0) if 1900 <= n <= 2099 else num_words(n)

    return re.sub(r"(?<![\d.,$])\b\d{1,4}\b(?![.,]\d)", repl, text)


def sentences(p: str) -> list[str]:
    return [s for s in SENT.split(p.strip()) if s]


def content_words(p: str) -> set[str]:
    return {w.lower() for w in WORD.findall(p) if w.lower() not in STOP and len(w) > 2}


def swap_synonyms(text: str, rng: random.Random, rate: float = 0.6) -> tuple[str, int]:
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        w = m.group(0)
        s = SYNONYMS.get(w.lower())
        if s is None or rng.random() > rate:
            return w
        count += 1
        return s.capitalize() if w[0].isupper() else s

    return WORD.sub(repl, text), count


def delete_words(text: str, rng: random.Random, frac: float = 0.2) -> str:
    words = text.split()
    keep = [w for w in words if rng.random() > frac]
    return " ".join(keep) if keep else text


def load_paragraphs() -> list[tuple[str, str]]:
    paras = []
    for f in sorted((ROOT / "reference_corpus" / "wikipedia").glob("*.txt")):
        body = f.read_text(encoding="utf-8").split("=" * 72 + "\n", 1)[-1]
        for p in body.split("\n"):
            if 40 <= len(p.split()) <= 160 and len(sentences(p)) >= 2:
                paras.append((f"wikipedia/{f.name}", p.strip()))
    for f in sorted((ROOT / "reference_corpus" / "case_sources").glob("*.md")):
        body = f.read_text(encoding="utf-8").split("---\n", 2)[-1]
        for p in body.split("\n\n"):
            if 40 <= len(p.split()) <= 160 and len(sentences(p)) >= 2 and not p.startswith("#"):
                paras.append((f"case_sources/{f.name}", p.strip()))
    return paras


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-type", type=int, default=30)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    paras = load_paragraphs()
    if len(paras) < 50:
        raise SystemExit(f"only {len(paras)} usable paragraphs; build the reference corpus first")
    k = args.per_type
    recs: list[dict] = []

    def add(a_src, a, b, label, typ, b_src=None):
        recs.append(
            {
                "a": a,
                "b": b,
                "label": label,
                "type": typ,
                "source": a_src if b_src is None else f"{a_src} || {b_src}",
                "a_words": len(a.split()),
                "b_words": len(b.split()),
            }
        )

    pool = paras[:]
    rng.shuffle(pool)
    it = iter(pool * 3)

    for _ in range(k):
        s, p = next(it)
        add(s, p, p, 1, "verbatim")
    for _ in range(k):  # 50-70% of the sentences, contiguous, embedded in an unrelated paragraph
        s, p = next(it)
        ss = sentences(p)
        n = max(1, round(len(ss) * rng.uniform(0.5, 0.7)))
        start = rng.randrange(0, len(ss) - n + 1)
        s2, other = rng.choice([x for x in paras if x[0] != s])
        add(s, p, " ".join(sentences(other)[:2] + ss[start : start + n]), 1, "partial_copy", s2)
    for _ in range(k):
        s, p = next(it)
        add(s, p, delete_words(p, rng, 0.2), 1, "deletion")
    for _ in range(k):
        s, p = next(it)
        ss = sentences(p)
        sh = ss[:]
        while sh == ss and len(ss) > 1:
            rng.shuffle(sh)
        add(s, p, " ".join(sh), 1, "sentence_shuffle")
    made = 0
    for s, p in pool:  # only paragraphs that contain convertible numbers
        if made >= k:
            break
        b = numbers_to_words(p)
        if b != p:
            add(s, p, b, 1, "number_to_words")
            made += 1
    made = 0
    for s, p in pool[::-1]:
        if made >= k:
            break
        b, c = swap_synonyms(p, rng, 0.8)
        if c >= 3:
            add(s, p, b, 1, "synonym_swap")
            made += 1
    for _ in range(k):
        s, p = next(it)
        b, _c = swap_synonyms(p, rng, 0.8)
        ss = sentences(b)
        rng.shuffle(ss)
        add(s, p, delete_words(" ".join(ss), rng, 0.1), 1, "light_paraphrase")
    # negatives
    for _ in range(2 * k):
        s, p = next(it)
        cw = content_words(p)
        cands = rng.sample([x for x in paras if x[0] != s], 40)
        best = max(
            cands,
            key=lambda x: len(cw & content_words(x[1])) / (len(cw | content_words(x[1])) or 1),
        )
        add(s, p, best[1], 0, "hard_negative_same_topic", best[0])
    for _ in range(k):
        s, p = next(it)
        s2, o = rng.choice([x for x in paras if x[0] != s])
        add(s, p, o, 0, "random_negative", s2)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    by = {}
    for r in recs:
        by[r["type"]] = by.get(r["type"], 0) + 1
    print(f"{len(paras)} source paragraphs -> {len(recs)} pairs -> {OUT.relative_to(ROOT)}")
    for t, n in by.items():
        print(f"  {t:28s} {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
