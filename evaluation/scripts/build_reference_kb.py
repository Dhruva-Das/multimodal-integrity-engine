"""Fetch the Wikipedia part of the reference knowledge base (reference_corpus/wikipedia/).

For each title: MediaWiki API, action=query, prop=extracts|revisions,
explaintext=1, redirects=1 (one title per request, because whole-article
extracts are limited to one page per call). Saves
reference_corpus/wikipedia/<Safe_Title>.txt with a small header, writes
reference_corpus/wikipedia/_manifest.json and reference_corpus/ATTRIBUTION.md
(CC BY-SA 4.0: title, permalink with oldid, revision id, retrieved date).

Usage: python -I evaluation/scripts/build_reference_kb.py
Standard library only. Uses a generic User-Agent and ~1 request per second.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reference_corpus" / "wikipedia"
UA = "integrity-engine-eval/0.1 (educational project)"
API = "https://en.wikipedia.org/w/api.php"
MIN_WORDS = 300
DELIM = "=" * 72

TITLES = [
    # quick commerce and Indian e-commerce
    "Quick commerce",
    "Dark store",
    "E-commerce in India",
    "Online grocer",
    "Retail in India",
    "Kirana",
    "Blinkit",
    "Zepto (company)",
    "Swiggy",
    "Zomato",
    "BigBasket",
    "Flipkart",
    "Reliance Retail",
    "Online food ordering",
    "Unified Payments Interface",
    "Digital India",
    "Classification of Indian cities",
    "Agricultural Produce Market Committee",
    # logistics and supply chain
    "Last mile (transportation)",
    "City logistics",
    "Supply chain",
    "Supply chain management",
    "Logistics",
    "Third-party logistics",
    "Warehouse",
    "Distribution center",
    "Order fulfillment",
    "Inventory",
    "Just-in-time manufacturing",
    "Demand forecasting",
    "Vehicle routing problem",
    "Fast-moving consumer goods",
    "Cold chain",
    "Food loss and waste",
    # EV fleets
    "Electric vehicle",
    "Battery electric vehicle",
    "Electric bicycle",
    "Charging station",
    "Electric motorcycles and scooters",
    "Electric vehicle battery",
    # unit economics and platform work
    "Unit economics",
    "Contribution margin",
    "Customer acquisition cost",
    "Customer lifetime value",
    "Economies of scale",
    "Gig worker",
    "Platform economy",
]


def api_get(params: dict, retries: int = 5) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == retries - 1:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 20 * (attempt + 1)
            time.sleep(wait)  # polite back-off on rate limiting
    raise RuntimeError("unreachable")


def safe_name(title: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", title).replace(" ", "_")


def fetch(title: str) -> dict | None:
    data = api_get(
        {
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
            "prop": "extracts|revisions",
            "explaintext": "1",
            "exsectionformat": "plain",
            "rvprop": "ids|timestamp",
            "titles": title,
        }
    )
    pages = data.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing") or "extract" not in pages[0]:
        return None
    p = pages[0]
    rev = p["revisions"][0]
    text = p["extract"]
    # drop trailing reference-ish sections
    text = re.split(
        r"\n(?:See also|References|External links|Notes|Further reading|Bibliography)\n", text
    )[0]
    return {
        "requested": title,
        "title": p["title"],
        "pageid": p["pageid"],
        "revid": rev["revid"],
        "rev_timestamp": rev["timestamp"],
        "text": text.strip(),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    today = _dt.date.today().isoformat()
    manifest, skipped = [], []
    for t in TITLES:
        try:
            r = fetch(t)
        except Exception as e:  # network or API error: record and continue
            skipped.append((t, f"error: {e}"))
            continue
        time.sleep(3.0)
        if r is None:
            skipped.append((t, "missing"))
            continue
        words = len(r["text"].split())
        if words < MIN_WORDS:
            skipped.append((t, f"stub ({words} words)"))
            continue
        url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(r["title"].replace(" ", "_"))
        perma = f"https://en.wikipedia.org/w/index.php?title={urllib.parse.quote(r['title'].replace(' ', '_'))}&oldid={r['revid']}"
        fname = safe_name(r["title"]) + ".txt"
        head = (
            f"title: {r['title']}\nurl: {url}\npermalink: {perma}\nrevid: {r['revid']}\n"
            f"revision_timestamp: {r['rev_timestamp']}\nretrieved: {today}\n"
            f"licence: CC BY-SA 4.0 (Wikipedia contributors); text unchanged except reference sections removed\n"
            f"{DELIM}\n"
        )
        (OUT / fname).write_text(head + r["text"] + "\n", encoding="utf-8")
        manifest.append(
            {k: r[k] for k in ("requested", "title", "pageid", "revid", "rev_timestamp")}
            | {
                "file": f"wikipedia/{fname}",
                "url": url,
                "permalink": perma,
                "words": words,
                "retrieved": today,
            }
        )
        print(f"ok   {r['title']} ({words} words, rev {r['revid']})")
    for t, why in skipped:
        print(f"skip {t}: {why}")
    (OUT / "_manifest.json").write_text(
        json.dumps({"articles": manifest, "skipped": skipped}, indent=2), encoding="utf-8"
    )
    write_attribution(manifest, today)
    return 0


def write_attribution(manifest: list[dict], today: str) -> None:
    lines = [
        "# Reference corpus: attribution and licences",
        "",
        "## Wikipedia articles (`wikipedia/`)",
        "",
        "Text from English Wikipedia, by Wikipedia contributors, licensed under the "
        "[Creative Commons Attribution-ShareAlike 4.0 International licence (CC BY-SA 4.0)]"
        "(https://creativecommons.org/licenses/by-sa/4.0/). Each file is the plain-text extract of the "
        "revision listed below (retrieved via the MediaWiki API on "
        + today
        + "). The text is **unchanged**, "
        "except that the 'See also', 'References', 'External links', 'Notes', 'Further reading' and "
        "'Bibliography' sections, tables, images and markup were dropped by the plain-text extract. "
        "The full author history of each article is available from the permalink (append `&action=history`). "
        "These files are redistributed under the same licence (CC BY-SA 4.0).",
        "",
        "| # | Article | Revision ID | Permalink | Words | Changes |",
        "|---|---|---|---|---|---|",
    ]
    for i, m in enumerate(sorted(manifest, key=lambda x: x["title"]), 1):
        lines.append(
            f"| {i} | [{m['title']}]({m['url']}) | {m['revid']} | [oldid={m['revid']}]({m['permalink']}) "
            f"| {m['words']} | unchanged (plain-text extract) |"
        )
    lines += [
        "",
        "## Case-source texts (`case_sources/`)",
        "",
        "Verbatim excerpts of U.S. federal government works (public domain under 17 U.S.C. 105). "
        "Source URL, publisher, publication date and the paragraphs used are in the header of each file. "
        "Congressional Research Service reports carry CRS's own notice that they are 'not subject to "
        "copyright protection in the United States' but 'may include copyrighted images or material from a "
        "third party'; only CRS-authored prose was excerpted (no figures, no quoted third-party passages).",
        "",
        "## Web cache (`_web_cache/`, created later by the engine)",
        "",
        "Pages fetched by the online search chain keep their own source licence; see the cache index.",
        "",
    ]
    (ROOT / "reference_corpus" / "ATTRIBUTION.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
