"""Independent evaluation on public data that was not used to build or tune the engine.

    python evaluation/independent/run.py clough|cpc|pan|ai [--dev]

PLAN.md fixes the data, sample sizes, seeds and scores. --dev runs a few items from
data reserved for debugging this script (PAN13 training pairs, unsampled items) and
writes to the temporary folder instead of results/.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT)]

from config import settings  # noqa: E402
from config.engine_config import load_engine_config  # noqa: E402
from evaluation.independent.plagdet import Span, combine, pair_totals  # noqa: E402
from evaluation.independent.stats import bootstrap, rate  # noqa: E402
from evaluation.metrics import auroc  # noqa: E402
from services.ai_detection.detector import assess_ai  # noqa: E402
from services.external.text_document import document_from_text  # noqa: E402
from services.masking.mask_runner import apply_masks  # noqa: E402
from services.matching.corpus import embed_documents  # noqa: E402
from services.matching.matcher import run_matching  # noqa: E402
from services.pipeline import RunOptions, _prepare, run_pipeline  # noqa: E402
from services.representation.encoder import get_encoder  # noqa: E402

DATA = ROOT / "data_raw" / "independent"
SEED, ROUNDS = 20261224, 1000
FLAGGED = {"MEDIUM", "HIGH"}


# --- helpers -----------------------------------------------------------------
def unwrap(text: str) -> str:
    """Join hard-wrapped lines, keeping blank lines as paragraph breaks.

    The engine reads plain text one line per paragraph, so a wrapped file would have its
    sentences cut at every line end. See PLAN.md.
    """
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", text.replace("\r\n", "\n"))
    blocks = (" ".join(b.split()) for b in re.split(r"\n\s*\n", text))
    return "\n\n".join(b for b in blocks if b)


def write_docx(path: Path, text: str) -> None:
    d = docx.Document()
    for paragraph in unwrap(text).split("\n\n"):
        d.add_paragraph(paragraph)
    d.save(path)


def write_reference(path: Path, title: str, text: str) -> None:
    path.write_text(f"title: {title}\n{'=' * 40}\n{unwrap(text)}", encoding="utf-8")


def run_batch(
    texts: dict[str, str], references: Path, config: Path | None = None
) -> dict[str, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in"
        src.mkdir()
        for name, text in texts.items():
            write_docx(src / f"{name}.docx", text)
        result = run_pipeline(
            RunOptions(
                input_dir=src,
                output_dir=Path(tmp) / "out",
                reference_dir=references,
                config_path=config,
                offline=True,
                ai_enabled=False,
                workers=0,
                cache_dir=None,
            )
        )
    return {r["document_id"].removesuffix(".docx"): r for r in result.reports}


def compact(report: dict) -> dict:
    top = max(report["external_matches"], key=lambda m: m.get("words", 0), default={})
    return {
        "risk": report["total_integrity_risk"],
        "external": report["scores"]["external_similarity_percentage"],
        "peer": report["scores"]["peer_similarity_percentage"],
        "excluded": report["excluded"]["excluded_percentage"],
        "top_source": top.get("source_id"),
    }


def with_ci(rows: list[dict], group: str, score) -> dict:
    groups = defaultdict(list)
    for r in rows:
        groups[r[group]].append(r)
    value = score(rows)
    return {
        "value": None if value is None else round(value, 3),
        "ci95": bootstrap(list(groups.values()), score, ROUNDS, SEED),
    }


def external_auroc(rows: list[dict]) -> float | None:
    if len({r["label"] for r in rows}) < 2:
        return None
    return auroc([r["external"] for r in rows], [r["label"] for r in rows])


# --- Clough & Stevenson: student answers copied from Wikipedia ------------------
def clough(dev: bool) -> tuple[dict, list[dict]]:
    with zipfile.ZipFile(DATA / "clough" / "mirror.zip") as z:
        names = {Path(n).name: n for n in z.namelist() if "__MACOSX" not in n}
        info = z.read(names["file_information.csv"]).decode().splitlines()[1:]
        table = [line.strip().split(",") for line in info if line.strip()]
        text = {f: z.read(names[f]).decode("utf-8", "replace") for f, _, _ in table}
    if dev:  # invented answers, so no real one is scored before the plan is committed
        source = " ".join(
            f"Item {i} in the store room was counted by clerk {i}." for i in range(30)
        )
        other = " ".join(
            f"Boat {i} left the harbour before the storm of day {i}." for i in range(30)
        )
        table = [("orig_taska.txt", "a", "orig")]
        table += [("x1_taska.txt", "a", "cut"), ("x2_taska.txt", "a", "non")]
        text = {"orig_taska.txt": source, "x1_taska.txt": source, "x2_taska.txt": other}
    answers = [(f.removesuffix(".txt"), task, cat) for f, task, cat in table if cat != "orig"]
    with tempfile.TemporaryDirectory() as tmp:
        refs = Path(tmp)
        for f, task, cat in table:
            if cat == "orig":
                write_reference(refs / f"{task}.txt", f"Task {task} source", text[f])
        batch = run_batch({n: text[f"{n}.txt"] for n, _, _ in answers}, refs)
        alone = {}
        for n, _, _ in answers:
            alone.update(run_batch({n: text[f"{n}.txt"]}, refs))

    rows = [
        {
            "id": n,
            "student": n.split("_")[0],
            "category": cat,
            "label": int(cat != "non"),
            **compact(batch[n]),
            "alone": compact(alone[n]),
        }
        for n, _, cat in answers
    ]

    def summary(items: list[dict]) -> dict:
        out = {
            "flagged_by_category": {
                c: rate(
                    sum(r["risk"] in FLAGGED for r in items if r["category"] == c),
                    sum(r["category"] == c for r in items),
                )
                for c in ("cut", "light", "heavy", "non")
            },
            "auroc_external": with_ci(items, "student", external_auroc),
        }
        hits = [r for r in items if r["risk"] in FLAGGED]
        out["precision"] = rate(sum(r["label"] for r in hits), len(hits))
        out["recall"] = rate(sum(r["label"] for r in hits), sum(r["label"] for r in items))
        return out

    single = [{**r, **r["alone"]} for r in rows]
    return {"whole_class": summary(rows), "one_at_a_time": summary(single)}, rows


# --- Webis-CPC-11: crowd-written paraphrases of book passages -------------------
def cpc(dev: bool) -> tuple[dict, list[dict]]:
    per_class = 5 if dev else 300
    with zipfile.ZipFile(DATA / "cpc11" / "a.zip") as z:

        def read(key: str, kind: str) -> str:
            return z.read(f"Webis-CPC-11/{key}-{kind}.txt").decode("utf-8", "replace")

        keys = sorted(
            (n.split("/")[1].split("-")[0] for n in z.namelist() if n.endswith("-metadata.txt")),
            key=int,
        )
        random.Random(SEED).shuffle(keys)
        if dev:
            keys.reverse()
        chosen, seen = [], set()
        for key in keys:
            if not re.search(r"Paraphrase:\s*Yes", read(key, "metadata")):
                continue
            original, paraphrase = read(key, "original"), read(key, "paraphrase")
            fingerprint = " ".join(original.lower().split())
            if fingerprint in seen or min(len(original.split()), len(paraphrase.split())) < 50:
                continue
            seen.add(fingerprint)
            chosen.append((key, original, paraphrase))
            if len(chosen) == 2 * per_class:
                break
    copied, unrelated = chosen[:per_class], chosen[per_class:]
    with tempfile.TemporaryDirectory() as tmp:
        for key, original, _ in copied:
            write_reference(Path(tmp) / f"{key}.txt", f"Passage {key}", original)
        reports = run_batch({k: p for k, _, p in copied + unrelated}, Path(tmp))
    rows = [
        {"id": k, "label": label, **compact(reports[k])}
        for label, group in ((1, copied), (0, unrelated))
        for k, _, _ in group
    ]
    pos, neg = rows[:per_class], rows[per_class:]
    limit = load_engine_config(None).risk.medium_overall
    return {
        "medium_threshold_pct": limit,
        "found": rate(sum(r["external"] >= limit for r in pos), len(pos)),
        "found_right_source": rate(
            sum(r["external"] >= limit and r["id"] in str(r["top_source"]) for r in pos), len(pos)
        ),
        "false_alarms": rate(sum(r["external"] >= limit for r in neg), len(neg)),
        "median_external_pct_of_paraphrases": sorted(r["external"] for r in pos)[len(pos) // 2],
        "auroc_external": with_ci(rows, "id", external_auroc),
    }, rows


# --- PAN text alignment: copied spans inside whole documents --------------------
PAIR_NAME = r"(suspicious-document\d+)-(source-document\d+)"
PAN = {
    "none": ("pan14", "01-no-plagiarism"),
    "verbatim": ("pan14", "02-no-obfuscation"),
    "random": ("pan14", "03-random-obfuscation"),
    "translation": ("pan13", "04-translation-obfuscation"),
    "summary": ("pan13", "05-summary-obfuscation"),
}


def open_pan(corpus: str) -> tuple[zipfile.ZipFile, str]:
    path = {
        "pan14": DATA / "pan14" / "a.zip",
        "pan13": DATA / "pan13" / "pan13-text-alignment-test-corpus2-2013-01-21.zip",
        "dev": DATA / "pan13" / "pan13-text-alignment-training-corpus-2013-01-21.zip",
    }[corpus]
    z = zipfile.ZipFile(path)
    return z, z.namelist()[0].split("/")[0]


def sentence_offsets(raw: str, sentences: list) -> dict[int, tuple[int, int]]:
    """Where each engine sentence sits in the raw file, found word by word in order."""
    words = [(m.group().lower(), m.start(), m.end()) for m in re.finditer(r"\w+", raw)]
    out, at = {}, 0
    for s in sentences:
        want = [w.lower() for w in re.findall(r"\w+", s.text)]
        if not want:
            continue
        for start in range(at, min(len(words), at + 400)):
            if [w for w, _, _ in words[start : start + len(want)]] == want:
                at = start + len(want)
                out[s.idx] = (words[start][1], words[at - 1][2])
                break
    return out


DEBUG_PAIRS = 6


def pan_pairs(z: zipfile.ZipFile, top: str, folder: str) -> dict[str, set[int]]:
    """Annotation file -> checksums of its two documents."""
    crc = {i.filename: i.CRC for i in z.infolist()}
    out = {}
    for name in sorted(n for n in crc if n.startswith(f"{top}/{folder}/suspicious")):
        susp, src = re.match(PAIR_NAME, Path(name).stem).groups()
        out[name] = {crc[f"{top}/susp/{susp}.txt"], crc[f"{top}/src/{src}.txt"]}
    return out


def debug_documents() -> set[int]:
    """The corpora share documents, so anything used for debugging is kept out of the test."""
    z, top = open_pan("dev")
    seen = set()
    for _, folder in PAN.values():
        pairs = pan_pairs(z, top, folder)
        for name in random.Random(SEED).sample(sorted(pairs), DEBUG_PAIRS):
            seen |= pairs[name]
    return seen


def pan(dev: bool) -> tuple[dict, list[dict]]:
    per_type = DEBUG_PAIRS if dev else 60
    excluded = set() if dev else debug_documents()
    cfg = load_engine_config(None)
    encoder = get_encoder(cfg.embedder.name, cfg.embedder.revision, cfg.embedder.batch_size, None)
    cases, found, rows = defaultdict(list), defaultdict(list), []
    placed = total = 0
    for kind, (corpus, folder) in PAN.items():
        z, top = open_pan("dev" if dev else corpus)
        files = sorted(n for n, crcs in pan_pairs(z, top, folder).items() if not crcs & excluded)
        for name in random.Random(SEED).sample(files, per_type):
            pair = Path(name).stem
            susp, src = re.match(PAIR_NAME, pair).groups()
            raw_q = z.read(f"{top}/susp/{susp}.txt").decode("utf-8")
            raw_s = z.read(f"{top}/src/{src}.txt").decode("utf-8")
            for f in ET.fromstring(z.read(name)).iter("feature"):
                if f.get("name") == "plagiarism":
                    q, s = int(f.get("this_offset")), int(f.get("source_offset"))
                    cases[kind].append(
                        Span(
                            pair,
                            q,
                            q + int(f.get("this_length")),
                            s,
                            s + int(f.get("source_length")),
                        )
                    )
            dq = document_from_text(f"q:{pair}", unwrap(raw_q), {}, cfg.segment)
            ds = document_from_text(f"s:{pair}", unwrap(raw_s), {}, cfg.segment)
            apply_masks([dq], cfg.masks, None)
            _prepare([dq, ds], encoder, cfg)
            result = run_matching(
                embed_documents([dq], encoder),
                embed_documents([ds], encoder, external=True),
                encoder,
                cfg,
            )
            at_q, at_s = (
                sentence_offsets(raw_q, dq.sentences),
                sentence_offsets(raw_s, ds.sentences),
            )
            placed += len(at_q) + len(at_s)
            total += len(dq.sentences) + len(ds.sentences)
            matches = result.matches.get(dq.doc_id, [])
            for m in matches:
                q = [at_q[i] for i in m.query.sentence_ids if i in at_q]
                s = [at_s[i] for i in m.source.sentence_ids if i in at_s]
                if q and s:
                    found[kind].append(
                        Span(
                            pair,
                            min(a for a, _ in q),
                            max(b for _, b in q),
                            min(a for a, _ in s),
                            max(b for _, b in s),
                        )
                    )
            rows.append({"id": pair, "kind": kind, "matches": len(matches)})
            if len(rows) % 25 == 0:
                print(len(rows), "pairs scored", flush=True)

    totals = {
        (r["kind"], r["id"]): pair_totals(
            [c for c in cases[r["kind"]] if c.pair == r["id"]],
            [d for d in found[r["kind"]] if d.pair == r["id"]],
        )
        for r in rows
    }

    def scores(kinds: list[str]) -> dict:
        chosen = [r for r in rows if r["kind"] in kinds]
        parts = [totals[r["kind"], r["id"]] for r in chosen]
        return {
            **combine(parts),
            "plagdet_ci95": bootstrap(
                [[t] for t in parts], lambda s: combine(s)["plagdet"], ROUNDS, SEED
            ),
            "documents_flagged": rate(sum(r["matches"] > 0 for r in chosen), len(chosen)),
        }

    return {
        **{k: scores([k]) for k in PAN if k != "none"},
        "all_with_clean_documents": scores(list(PAN)),
        "clean_documents_flagged": rate(
            sum(r["matches"] > 0 for r in rows if r["kind"] == "none"), per_type
        ),
        "sentences_located": round(placed / total, 4),
    }, rows


# --- DACTYL / ELLIPSE: essays by English learners and LLM essays on the same topics --
def ai(dev: bool) -> tuple[dict, list[dict]]:
    cfg = load_engine_config(None)
    lines = (DATA / "dactyl" / "sample.jsonl").read_text(encoding="utf-8").splitlines()
    items = [json.loads(line) for line in lines]
    if dev:  # invented text, so no sampled essay is scored before the plan is committed
        items = [
            {
                "id": i,
                "label": i % 2,
                "model": "dev",
                "text": f"Essay {i}. " + "The school bus was late again today. " * 60,
            }
            for i in range(4)
        ]
    rows = []
    for item in items:
        doc = document_from_text(str(item["id"]), item["text"], {}, cfg.segment)
        a = assess_ai(doc, cfg.ai)
        rows.append(
            {
                "id": item["id"],
                "label": item["label"],
                "model": item["model"],
                "band": str(a.band),
                "probability": a.probability,
            }
        )
        if len(rows) % 50 == 0:
            print(len(rows), "essays scored", flush=True)
    human = [r for r in rows if r["label"] == 0]
    llm = [r for r in rows if r["label"] == 1]
    elevated = [r for r in rows if r["band"] == "ELEVATED"]

    def score(sample: list[dict]) -> float | None:
        s = [r for r in sample if r["probability"] is not None]
        if len({r["label"] for r in s}) < 2:
            return None
        return auroc([r["probability"] for r in s], [r["label"] for r in s])

    return {
        "humans_called_ai": rate(sum(r["band"] == "ELEVATED" for r in human), len(human)),
        "ai_found": rate(sum(r["band"] == "ELEVATED" for r in llm), len(llm)),
        "precision": rate(sum(r["label"] for r in elevated), len(elevated)),
        "auroc": with_ci(rows, "id", score),
        "no_verdict": {
            "human": sum(r["probability"] is None for r in human),
            "ai": sum(r["probability"] is None for r in llm),
        },
        "ai_found_by_model": {
            m: rate(
                sum(r["band"] == "ELEVATED" for r in llm if r["model"] == m),
                sum(r["model"] == m for r in llm),
            )
            for m in sorted({r["model"] for r in llm})
        },
    }, rows


TASKS = {"clough": clough, "cpc": cpc, "pan": pan, "ai": ai}


def main(tasks: dict = TASKS, description: str | None = __doc__, seed: int = SEED) -> None:
    p = argparse.ArgumentParser(description=description)
    p.add_argument("task", choices=tasks)
    p.add_argument("--dev", action="store_true")
    args = p.parse_args()
    if settings.ENGINE_CONFIG_PATH:
        sys.exit("unset ENGINE_CONFIG_PATH: this evaluation uses the default configuration")
    git = ["git", "-C", str(ROOT)]
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(
        [
            *git,
            "status",
            "--porcelain",
            "--",
            "server",
            "evaluation",
            ":!evaluation/independent/results",
        ],
        text=True,
    )
    if dirty and not args.dev:
        sys.exit("commit server/ and evaluation/ first, so the result names the code it tested")

    start = time.time()
    summary, rows = tasks[args.task](args.dev)
    result = {
        "task": args.task,
        "commit": commit,
        "config_hash": load_engine_config(None).config_hash(),
        "seed": seed,
        "seconds": round(time.time() - start),
        "summary": summary,
    }
    print(json.dumps(result, indent=2))
    out = Path(tempfile.gettempdir()) if args.dev else Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{'dev-' if args.dev else ''}{args.task}.json"
    path.write_text(json.dumps({**result, "items": rows}, indent=1) + "\n", encoding="utf-8")
    print("written to", path)


if __name__ == "__main__":
    main()
