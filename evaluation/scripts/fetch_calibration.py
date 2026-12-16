"""Download small paraphrase-calibration subsets via the Hugging Face datasets-server rows API.

Writes data_raw/calibration/<name>.jsonl with fields
{a, b, label, source, ...extra}; label is 1 = paraphrase / same meaning,
0 = not a paraphrase. Raw graded scores (STS-B 0-5) are kept in "score".
Also writes data_raw/calibration/_manifest.json (counts, licences, URLs, date).

Usage: python -I evaluation/scripts/fetch_calibration.py
Standard library only. Small subsets only (a few hundred rows in total).
"""

from __future__ import annotations

import datetime as _dt
import json
import random
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data_raw" / "calibration"
UA = "integrity-engine-eval/0.1 (educational project)"
ROWS = "https://datasets-server.huggingface.co/rows"

SOURCES = [
    # name, dataset, config, split, offset, n, licence, commit_safe
    (
        "paws",
        "google-research-datasets/paws",
        "labeled_final",
        "test",
        0,
        200,
        "PAWS licence: 'may be freely used for any purpose' (Google); sentences from Wikipedia (CC BY-SA)",
        True,
    ),
    ("apty", "worta/apty", "APTY-base", "train", 0, 100, "CC BY-SA 4.0", True),
    (
        "stsb",
        "nyu-mll/glue",
        "stsb",
        "validation",
        0,
        200,
        "GLUE card defers to original sources (mixed: news, captions, forums); unclear",
        False,
    ),
    (
        "mrpc",
        "nyu-mll/glue",
        "mrpc",
        "test",
        0,
        100,
        "Microsoft Research Paraphrase Corpus: MSR licence terms; not redistributable here",
        False,
    ),
]


def rows(dataset: str, config: str, split: str, offset: int, n: int) -> list[dict]:
    out = []
    while len(out) < n:
        length = min(100, n - len(out))
        q = urllib.parse.urlencode(
            {
                "dataset": dataset,
                "config": config,
                "split": split,
                "offset": offset + len(out),
                "length": length,
            }
        )
        req = urllib.request.Request(f"{ROWS}?{q}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
        batch = [x["row"] for x in data.get("rows", [])]
        if not batch:
            break
        out.extend(batch)
        time.sleep(0.5)
    return out


def convert(name: str, row: dict) -> dict | None:
    if name == "paws":
        return {
            "a": row["sentence1"],
            "b": row["sentence2"],
            "label": int(row["label"]),
            "kind": "paws_adversarial" if row["label"] == 0 else "paws_paraphrase",
        }
    if name == "apty":
        if not row.get("original") or not row.get("paraphrase"):
            return None
        return {
            "a": row["original"],
            "b": row["paraphrase"],
            "label": 1,
            "kind": "paraphrase_type:" + str(row.get("apt", "")),
        }
    if name == "stsb":
        s = float(row["label"])
        lab = 1 if s >= 4.0 else 0 if s <= 2.0 else None
        return {
            "a": row["sentence1"],
            "b": row["sentence2"],
            "label": lab,
            "score": s,
            "kind": "sts_graded (label: >=4 -> 1, <=2 -> 0, else null)",
        }
    if name == "mrpc":
        return {
            "a": row["sentence1"],
            "b": row["sentence2"],
            "label": int(row["label"]),
            "kind": "news_paraphrase",
        }
    raise ValueError(name)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    random.seed(13)
    today = _dt.date.today().isoformat()
    manifest = []
    for name, ds, cfg, split, off, n, lic, safe in SOURCES:
        try:
            raw = rows(ds, cfg, split, off, n)
        except Exception as e:
            print(f"FAIL {name}: {e}")
            manifest.append({"name": name, "dataset": ds, "error": str(e)})
            continue
        recs = [r for r in (convert(name, x) for x in raw) if r]
        for i, r in enumerate(recs):
            r["source"] = f"{ds}:{cfg}:{split}:{off + i}"
        with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        pos = sum(1 for r in recs if r["label"] == 1)
        neg = sum(1 for r in recs if r["label"] == 0)
        manifest.append(
            {
                "name": name,
                "dataset": ds,
                "config": cfg,
                "split": split,
                "offset": off,
                "rows": len(recs),
                "positives": pos,
                "negatives": neg,
                "url": f"https://huggingface.co/datasets/{ds}",
                "licence": lic,
                "commit_safe": safe,
                "retrieved": today,
            }
        )
        print(f"ok   {name}: {len(recs)} pairs ({pos} pos / {neg} neg)")
    (OUT / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
