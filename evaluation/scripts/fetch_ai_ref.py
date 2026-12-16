"""Assemble the AI-detection held-out reference set (DESIGN.md §19.2).

Two parts, ~50 documents, roughly half human / half AI:

1. Out-of-domain argumentative essays from MAGE (yaful/MAGE, test split, CMV domain):
   15 human texts (Reddit r/ChangeMyView, written before 2022) and 15 machine continuations by
   gpt-3.5-turbo / text-davinci-003, each >= 200 words. Saved to data_raw/ai_ref/mage/ (not committed:
   upstream Reddit text, licence statements on the card disagree).
2. In-domain business / policy prose (evaluation/ai_ref_domain/):
   human/  10 verbatim excerpts of pre-Nov-2022 U.S. government works (CRS, USDA ERS; public domain),
           assembled here from data_raw/sources/ (paragraphs not used in the graded originals).
   ai/     10 texts written by an LLM (claude-opus-5-5) for the same topics; prompts in each header.
           (dataset_src/llm/llm_spare.md is deliberately NOT included: it shares the GreenCart case and
           figures with the graded AI positive sub_06, so it would leak into threshold setting.)

Why not HC3 / Ghostbuster / PERSUADE / OUTFOX / RAID: they are in (or overlap) the training data of
the MVP detector tabularisai/ai-text-detection (see evaluation/DATASETS.md).

Writes data_raw/ai_ref/manifest.jsonl: {id, path, label (1 = AI, 0 = human), part, source, words, licence}.

Usage: python -I evaluation/scripts/fetch_ai_ref.py
Standard library only.
"""

from __future__ import annotations

import datetime as _dt
import json
import random
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation" / "scripts"))
import build_originals as bo  # noqa: E402  (reuses the paragraph loader / cleaner)

UA = "integrity-engine-eval/0.1 (educational project)"
API = "https://datasets-server.huggingface.co/filter"
OUT = ROOT / "data_raw" / "ai_ref"
DOMAIN = ROOT / "evaluation" / "ai_ref_domain"
N_MAGE = 15
MIN_WORDS = 200

HUMAN_DOMAIN = [
    # id, source slug, paragraph indices, prefixes to strip, title, url, date
    (
        "H01",
        "crs_R46231",
        [36, 37, 38],
        {},
        "Electric Vehicles: A Primer (R46231)",
        "https://www.everycrsreport.com/reports/R46231.html",
        "2020-02-14",
    ),
    (
        "H02",
        "crs_R46231",
        [42, 48],
        {},
        "Electric Vehicles: A Primer (R46231)",
        "https://www.everycrsreport.com/reports/R46231.html",
        "2020-02-14",
    ),
    (
        "H03",
        "crs_R46231",
        [173, 180],
        {},
        "Electric Vehicles: A Primer (R46231)",
        "https://www.everycrsreport.com/reports/R46231.html",
        "2020-02-14",
    ),
    (
        "H04",
        "crs_R47227",
        [34, 48, 52, 60],
        {},
        "Critical Minerals in Electric Vehicle Batteries (R47227)",
        "https://www.everycrsreport.com/reports/R47227.html",
        "2022-08-29",
    ),
    (
        "H05",
        "crs_R46332",
        [30, 32],
        {},
        "Fintech: Overview (R46332)",
        "https://www.everycrsreport.com/reports/R46332.html",
        "2020-04-28",
    ),
    (
        "H06",
        "crs_R46332",
        [40, 42],
        {},
        "Fintech: Overview (R46332)",
        "https://www.everycrsreport.com/reports/R46332.html",
        "2020-04-28",
    ),
    (
        "H07",
        "crs_R46332",
        [45, 46],
        {},
        "Fintech: Overview (R46332)",
        "https://www.everycrsreport.com/reports/R46332.html",
        "2020-04-28",
    ),
    (
        "H08",
        "crs_R46713",
        [18, 19, 45],
        {},
        "Farmer Protests in India (R46713)",
        "https://www.everycrsreport.com/reports/R46713.html",
        "2021-03-01",
    ),
    (
        "H09",
        "crs_IN11919",
        [20, 21, 23],
        {
            20: "Key Policy Issues for Food Assistance Global Emergency Food Operations.",
            21: "Development Food Assistance.",
        },
        "Russia's Invasion of Ukraine: Implications for Global Food Prices (IN11919)",
        "https://www.everycrsreport.com/reports/IN11919.html",
        "2022-05-02",
    ),
    (
        "H10",
        "ers_food_spending_2021",
        [19, 22, 23],
        {},
        "Food Spending by U.S. Consumers Fell Almost 8 Percent in 2020",
        "https://www.ers.usda.gov/amber-waves/2021/october/food-spending-by-u-s-consumers-fell-almost-8-percent-in-2020",
        "2021-10",
    ),
]


def mage_rows(where: str, want: int, rng: random.Random) -> list[dict]:
    rows, offset = [], 0
    while offset < 1500:
        q = urllib.parse.urlencode(
            {
                "dataset": "yaful/MAGE",
                "config": "default",
                "split": "test",
                "where": where,
                "offset": offset,
                "length": 100,
            }
        )
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": UA})
        for attempt in range(3):  # the filter endpoint is occasionally slow
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    batch = json.loads(r.read().decode("utf-8")).get("rows", [])
                break
            except (TimeoutError, OSError):
                if attempt == 2:
                    raise
                time.sleep(10)
        if not batch:
            break
        rows += [b for b in batch if len(b["row"]["text"].split()) >= MIN_WORDS]
        offset += 100
        time.sleep(0.5)
    rng.shuffle(rows)
    return rows[:want]


def build_domain_human(today: str) -> list[dict]:
    out = []
    (DOMAIN / "human").mkdir(parents=True, exist_ok=True)
    for hid, slug, idx, strip, title, url, date in HUMAN_DOMAIN:
        paras = bo.load_paragraphs(slug)
        parts = [bo.clean(paras[i], strip.get(i), slug.startswith("crs_")) for i in idx]
        if hid == "H09":  # source paragraph 21 continues mid-sentence in paragraph 23
            parts = [parts[0], parts[1] + " " + parts[2]]
        text = "\n\n".join(parts)
        head = (
            f"---\nid: {hid}\nlabel: human\nauthor: human (verbatim excerpt, U.S. government work)\n"
            f"source_title: {title}\nsource_url: {url}\nsource_published: {date}\n"
            f"licence: public domain (17 U.S.C. 105)\nraw_copy: data_raw/sources/{slug}.txt\n"
            f"paragraphs_used: {', '.join(map(str, idx))}\nretrieved: {today}\n"
            f"edits: {'footnote markers removed; ' if slug.startswith('crs_') else ''}run-in headings removed"
            f"{'; source paragraphs 21 and 23 joined (one sentence split by a page break, paragraph 22 is a sidebar)' if hid == 'H09' else ''}\n---\n"
        )
        p = DOMAIN / "human" / f"{hid}.md"
        p.write_text(head + text + "\n", encoding="utf-8")
        out.append(
            {
                "id": hid,
                "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                "label": 0,
                "part": "domain",
                "source": url,
                "words": len(text.split()),
                "licence": "public domain",
                "date": date,
            }
        )
    return out


def domain_ai() -> list[dict]:
    out = []
    for p in sorted((DOMAIN / "ai").glob("*.md")):
        body = p.read_text(encoding="utf-8").split("---\n", 2)[2]
        out.append(
            {
                "id": p.stem.split("_")[0],
                "path": str(p.relative_to(ROOT)).replace("\\", "/"),
                "label": 1,
                "part": "domain",
                "source": "llm:claude-opus-5-5",
                "words": len(body.split()),
                "licence": "own generation (no third-party rights)",
            }
        )
    return out


def main() -> int:
    today = _dt.date.today().isoformat()
    rng = random.Random(7)
    (OUT / "mage").mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    picks = [
        ("human", 0, "\"src\"='cmv_human'"),
        (
            "machine",
            1,
            "\"src\" LIKE 'cmv_machine%gpt-3.5%' OR \"src\" LIKE 'cmv_machine%davinci-003%'",
        ),
    ]
    for kind, label, where in picks:
        for k, item in enumerate(mage_rows(where, N_MAGE, rng), 1):
            r = item["row"]
            mid = f"M{'H' if label == 0 else 'A'}{k:02d}"
            path = OUT / "mage" / f"{mid}.txt"
            path.write_text(r["text"], encoding="utf-8")
            # note: MAGE uses label 1 = human, 0 = machine; we store our own convention (1 = AI)
            manifest.append(
                {
                    "id": mid,
                    "path": str(path.relative_to(ROOT)).replace("\\", "/"),
                    "label": label,
                    "part": "mage_cmv",
                    "source": f"yaful/MAGE:test:{item['row_idx']}:{r['src']}",
                    "words": len(r["text"].split()),
                    "licence": "MAGE card Apache-2.0 / GitHub CC BY 4.0; upstream Reddit text (data_raw only)",
                    "retrieved": today,
                }
            )
        print(f"ok   MAGE {kind}: {sum(1 for m in manifest if m['label'] == label)} docs")
    manifest += build_domain_human(today)
    manifest += domain_ai()
    with (OUT / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for m in manifest:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    n_ai = sum(m["label"] for m in manifest)
    print(
        f"total {len(manifest)} docs: {n_ai} AI / {len(manifest) - n_ai} human -> data_raw/ai_ref/manifest.jsonl"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
