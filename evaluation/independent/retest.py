"""Re-test of the false-alarm and AI-verdict fixes on data the first evaluation did not use.

    python evaluation/independent/retest.py <classmates|rewording|essays> [--dev]

RETEST_PLAN.md fixes the data, sizes and scores. Every item is scored under the old and
the new rule, so the comparison is on the same texts. --dev uses only invented texts or
texts the first evaluation already scored.
"""

import json
import random
import re
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT)]

from config.engine_config import load_engine_config  # noqa: E402
from evaluation.independent.run import DATA, FLAGGED, compact, main, run_batch  # noqa: E402
from evaluation.independent.run import SEED as FIRST_SEED  # noqa: E402
from evaluation.independent.stats import rate  # noqa: E402
from services.ai_detection.detector import assess_ai  # noqa: E402
from services.external.text_document import document_from_text  # noqa: E402

SEED = 20261225
OLD_RULE = "evidence:\n  min_shared_wording_peer: 0.0\n"


def both_rules(texts: dict[str, str]) -> dict[str, dict[str, dict]]:
    """Reports for one batch of classmates, no reference library, under each rule."""
    with tempfile.TemporaryDirectory() as tmp:
        empty = Path(tmp) / "references"
        empty.mkdir()
        old = Path(tmp) / "old.yaml"
        old.write_text(OLD_RULE, encoding="utf-8")
        return {"old": run_batch(texts, empty, old), "new": run_batch(texts, empty)}


# --- honest essays by different students on the same topic -----------------------
def classmates(dev: bool) -> tuple[dict, list[dict]]:
    groups: dict[str, dict[str, str]] = defaultdict(dict)
    if dev:
        with zipfile.ZipFile(DATA / "clough" / "mirror.zip") as z:
            for n in z.namelist():
                if re.fullmatch(r"g[01]p\w_taska\.txt", Path(n).name) and "__MACOSX" not in n:
                    groups["dev"][Path(n).stem] = z.read(n).decode("utf-8", "replace")
    else:
        for line in (DATA / "dactyl" / "classes.jsonl").read_text("utf-8").splitlines():
            r = json.loads(line)
            groups[r["topic"]][str(r["id"])] = r["text"]
    rows = []
    for topic, texts in groups.items():
        reports = both_rules(texts)
        rows += [
            {"id": k, "topic": topic, **{rule: compact(reports[rule][k]) for rule in reports}}
            for k in texts
        ]
        print(topic, "done", flush=True)
    return {
        rule: {
            "honest_flagged": rate(sum(r[rule]["risk"] in FLAGGED for r in rows), len(rows)),
            "honest_high": rate(sum(r[rule]["risk"] == "HIGH" for r in rows), len(rows)),
            "flagged_by_topic": {
                t: sum(r[rule]["risk"] in FLAGGED for r in rows if r["topic"] == t) for t in groups
            },
        }
        for rule in ("old", "new")
    }, rows


# --- one student rewords another student's passage --------------------------------
def rewording(dev: bool) -> tuple[dict, list[dict]]:
    pairs, per_batch = (5, 5) if dev else (300, 50)
    with zipfile.ZipFile(DATA / "cpc11" / "a.zip") as z:

        def read(key: str, kind: str) -> str:
            return z.read(f"Webis-CPC-11/{key}-{kind}.txt").decode("utf-8", "replace")

        def fingerprint(key: str) -> str:
            return " ".join(read(key, "original").lower().split())

        keys = sorted(
            (n.split("/")[1].split("-")[0] for n in z.namelist() if n.endswith("-metadata.txt")),
            key=int,
        )
        first = json.loads((Path(__file__).parent / "results" / "cpc.json").read_text("utf-8"))
        first_keys = [r["id"] for r in first["items"]]
        # the script for the first evaluation was debugged on the tail of its shuffle
        shuffled = keys[:]
        random.Random(FIRST_SEED).shuffle(shuffled)
        seen = {fingerprint(k) for k in first_keys + shuffled[-50:]}
        random.Random(SEED).shuffle(keys)
        if dev:
            keys, seen = first_keys, set()
        chosen = []
        for key in keys:
            original, paraphrase = read(key, "original"), read(key, "paraphrase")
            if (
                fingerprint(key) in seen
                or not re.search(r"Paraphrase:\s*Yes", read(key, "metadata"))
                or min(len(original.split()), len(paraphrase.split())) < 50
            ):
                continue
            seen.add(fingerprint(key))
            chosen.append((key, original, paraphrase))
            if len(chosen) == pairs:
                break
    rows = []
    for i in range(0, len(chosen), per_batch):
        part = chosen[i : i + per_batch]
        texts = {f"{k}_{kind}": t for k, o, p in part for kind, t in (("o", o), ("p", p))}
        reports = both_rules(texts)
        for key, _, _ in part:
            row = {"id": key}
            for rule, found in reports.items():
                report = found[f"{key}_p"]
                partners = {m["matched_file"].removesuffix(".docx") for m in report["peer_matches"]}
                row[rule] = {
                    **compact(report),
                    "right": f"{key}_o" in partners,
                    "wrong": len(partners - {f"{key}_o"}),
                }
            rows.append(row)
        print(len(rows), "pairs scored", flush=True)
    return {
        rule: {
            "caught": rate(
                sum(r[rule]["risk"] in FLAGGED and r[rule]["right"] for r in rows), len(rows)
            ),
            "matched_to_someone_else": rate(sum(r[rule]["wrong"] > 0 for r in rows), len(rows)),
        }
        for rule in ("old", "new")
    }, rows


# --- AI verdicts: human and LLM essays ---------------------------------------------
def essays(dev: bool) -> tuple[dict, list[dict]]:
    cfg = load_engine_config(None)
    lines = (DATA / "dactyl" / "essays.jsonl").read_text("utf-8").splitlines()
    items = [json.loads(line) for line in lines]
    if dev:
        text = "The school bus was late again today. " * 60
        items = [{"id": i, "label": i % 2, "model": "dev", "text": text} for i in range(2)]
    rows = []
    for item in items:
        a = assess_ai(document_from_text(str(item["id"]), item["text"], {}, cfg.segment), cfg.ai)
        if a.classifier_score is not None and a.zero_shot_prob is None:
            raise RuntimeError("the second detector did not run")
        # the old rule withheld the verdict whenever the two detectors disagreed
        split = (
            a.zero_shot_prob is not None
            and abs(a.classifier_score - a.zero_shot_prob) > cfg.ai.disagreement
            and str(a.band) != "INSUFFICIENT_TEXT"
        )
        rows.append(
            {
                "id": item["id"],
                "label": item["label"],
                "model": item["model"],
                "old": "INCONCLUSIVE" if split else str(a.band),
                "new": str(a.band),
                "probability": a.probability,
                "classifier": a.classifier_score,
                "zero_shot": a.zero_shot_prob,
            }
        )
        if len(rows) % 50 == 0:
            print(len(rows), "essays scored", flush=True)
    human = [r for r in rows if r["label"] == 0]
    llm = [r for r in rows if r["label"] == 1]
    return {
        rule: {
            "humans_called_ai": rate(sum(r[rule] == "ELEVATED" for r in human), len(human)),
            "ai_found": rate(sum(r[rule] == "ELEVATED" for r in llm), len(llm)),
        }
        for rule in ("old", "new")
    }, rows


if __name__ == "__main__":
    main({"classmates": classmates, "rewording": rewording, "essays": essays}, __doc__, SEED)
