"""Evaluate the engine against the sample dataset's ground truth.

    python evaluation/evaluate.py --dataset sample_submissions --out evaluation/results

Runs the pipeline on each scenario folder (S1-S4), the full batch (S5) and S4
again with the case prompt as an explicit --template, offline so the numbers
are reproducible. Then computes document-level confusion matrices, pair-level
precision/recall, passage overlap for the planted copies, degraded-file status
accuracy, ASR word error rate, the AI detector on a held-out set, the threshold
sweep on calibration pairs and two simpler baselines.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT))

from config.engine_config import load_engine_config  # noqa: E402
from evaluation.ablations import chunk_only_pairs, lexical_only_pairs  # noqa: E402
from evaluation.ai_eval import evaluate_ai  # noqa: E402
from evaluation.metrics import confusion, pair_level, span_overlap  # noqa: E402
from evaluation.threshold_sweep import sweep  # noqa: E402
from services.pipeline import RunOptions, run_pipeline  # noqa: E402

RISKS = ["LOW", "MEDIUM", "HIGH", "UNABLE_TO_ASSESS"]
PEER_PAIRS = [
    ("sub_01.pdf", "sub_02.pdf"),
    ("sub_01.pdf", "sub_12.docx"),
    ("sub_02.pdf", "sub_12.docx"),
    ("sub_07.docx", "sub_08.docx"),
    ("sub_03.pdf", "pitch_01.mp4"),
]


def run_folder(
    dataset: Path,
    files: list[str] | None,
    out: Path,
    template: Path | None = None,
    config: Path | None = None,
) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)
        for f in files or [p.name for p in dataset.iterdir() if p.name != "dataset_manifest.json"]:
            shutil.copy2(dataset / f, src / f)
        result = run_pipeline(
            RunOptions(
                input_dir=src,
                output_dir=out,
                offline=True,
                template_paths=[template] if template else [],
                reference_dir=ROOT / "reference_corpus",
                cache_dir=ROOT / ".cache",
                config_path=config,
            )
        )
    return {"reports": {r["document_id"]: r for r in result.reports}, "summary": result.summary}


def risk_confusion(runs: dict, manifest: dict) -> dict:
    out, all_pairs = {}, []
    for run_name, run in runs.items():
        expected_run = run_name.split("+")[0]
        pairs = []
        for f in manifest["files"]:
            exp = f["expected_risk"].get(expected_run)
            if exp and f["file"] in run["reports"]:
                pairs.append((exp, run["reports"][f["file"]]["total_integrity_risk"]))
        out[run_name] = {
            **confusion(pairs, RISKS),
            "mismatches": [
                {
                    "file": f,
                    "expected": e,
                    "predicted": run["reports"][f]["total_integrity_risk"],
                    "why": run["reports"][f]["risk_rationale"],
                }
                for f, e in (
                    (x["file"], x["expected_risk"].get(expected_run)) for x in manifest["files"]
                )
                if e and f in run["reports"] and run["reports"][f]["total_integrity_risk"] != e
            ],
        }
        all_pairs += pairs
    out["all_runs"] = confusion(all_pairs, RISKS)
    return out


def passage_metrics(s5: dict, manifest: dict) -> dict:
    reps = s5["reports"]
    rel = {r["id"]: r for r in manifest["relations"]}
    out = {}

    def passages(doc, pred):
        r = reps[doc]
        ms = r["peer_matches"] + r["multimodal_matches"] + r["external_matches"]
        # the same query passage can match several sources (e.g. an original and its copy)
        return list(dict.fromkeys(m["query_passage"] for m in ms if pred(m)))

    out["R1_partial_copy"] = span_overlap(
        rel["R1"]["text"],
        passages("sub_02.pdf", lambda m: m["matched_file"] in ("sub_01.pdf", "sub_12.docx")),
    )
    out["R4_external_verbatim"] = span_overlap(
        rel["R4"]["text"],
        passages("sub_11.docx", lambda m: "Dark_store" in str(m.get("source_id", ""))),
    )
    out["R5_external_paraphrase"] = span_overlap(
        rel["R5"]["text"], passages("sub_11.docx", lambda m: "CS1" in str(m.get("source_id", "")))
    )
    out["R6_cross_modal"] = span_overlap(
        rel["R6"]["script"], passages("pitch_01.mp4", lambda m: m["matched_file"] == "sub_03.pdf")
    )
    mm = reps["pitch_01.mp4"]["multimodal_matches"]
    out["R6_location"] = {
        "has_timestamp": bool(mm and "query_timestamp" in mm[0]["location"]),
        "has_pdf_page": bool(mm and "matched_page" in mm[0]["location"]),
        "location": mm[0]["location"] if mm else None,
    }
    return out


def status_accuracy(runs: dict, manifest: dict) -> dict:
    rows = []
    for f in manifest["files"]:
        if not f.get("expected_code"):
            continue
        for run_name, run in runs.items():
            if f["file"] in run["reports"]:
                codes = [i["code"] for i in run["reports"][f["file"]]["issues"]]
                rows.append(
                    {
                        "file": f["file"],
                        "run": run_name,
                        "expected": f["expected_code"],
                        "got": codes,
                        "ok": f["expected_code"] in codes,
                    }
                )
    return {
        "accuracy": round(sum(r["ok"] for r in rows) / len(rows), 3) if rows else None,
        "rows": rows,
    }


def asr_wer(dataset: Path, manifest: dict) -> dict:
    import jiwer

    from config.engine_config import EngineConfig
    from services.ingestion.media_extractor import extract_media
    from services.normalization.match_text import normalize_for_matching

    cfg, out = EngineConfig(), {}
    for name, script in manifest.get("speech_scripts", {}).items():
        res = extract_media(dataset / name, cfg.media, cfg.limits)
        hyp = " ".join(u.text for u in res.units)
        out[name] = {
            "wer_raw": round(jiwer.wer(script.lower(), hyp.lower()), 3),
            "wer_normalised": round(
                jiwer.wer(normalize_for_matching(script), normalize_for_matching(hyp)), 3
            ),
            "hypothesis": hyp,
        }
    return out


def ablation_metrics(dataset: Path, s5: dict, no_mask_run: dict | None) -> dict:
    from config.engine_config import EngineConfig
    from services.ingestion.discovery import discover
    from services.ingestion.extract_cache import ExtractCache
    from services.ingestion.extraction_runner import extract_all
    from services.masking.mask_runner import apply_masks
    from services.normalization.segmenter import segment_document

    cfg = EngineConfig()
    docs = extract_all(
        discover(dataset, cfg.discover).candidates,
        cfg,
        workers=2,
        cache=ExtractCache(ROOT / ".cache" / "extract"),
    )
    for d in docs:
        segment_document(d, cfg.segment)
    docs = [d for d in docs if not d.failed and d.sentences]
    ids = [d.doc_id for d in docs]
    positives = {frozenset(p) for p in PEER_PAIRS}

    def flagged(summary: dict) -> set[frozenset]:
        m = summary["similarity_matrix"]
        return {frozenset((a, b)) for a in m for b, v in m[a].items() if v > 0}

    rows = {"engine": pair_level(ids, positives, flagged(s5["summary"]))}
    if no_mask_run is not None:
        rows["engine_without_template_masks"] = pair_level(
            ids, positives, flagged(no_mask_run["summary"])
        )
    rows["chunk_only_cosine_0.80_unmasked"] = pair_level(
        ids, positives, chunk_only_pairs(docs, cfg)
    )
    rows["lexical_only_containment_0.5_unmasked"] = pair_level(
        ids, positives, lexical_only_pairs(docs)
    )
    apply_masks(docs, cfg.masks)
    rows["chunk_only_cosine_0.80_masked"] = pair_level(
        ids, positives, chunk_only_pairs(docs, cfg, assessable_only=True)
    )
    rows["lexical_only_containment_0.5_masked"] = pair_level(
        ids, positives, lexical_only_pairs(docs, assessable_only=True)
    )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=ROOT / "sample_submissions")
    ap.add_argument("--out", type=Path, default=ROOT / "evaluation" / "results")
    ap.add_argument("--skip-sweep", action="store_true")
    ap.add_argument("--skip-ai", action="store_true")
    args = ap.parse_args()
    manifest = json.loads((args.dataset / "dataset_manifest.json").read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    started = time.time()

    runs = {}
    for name, files in manifest["scenario_folders"].items():
        print(f"running {name}")
        runs[name] = run_folder(
            args.dataset, None if files == "all" else files, args.out / "runs" / name
        )
    with tempfile.TemporaryDirectory() as tmp:
        template = Path(tmp) / "case_prompt.txt"
        template.write_text(manifest["template_text"], encoding="utf-8")
        print("running S4 with --template")
        runs["S4+template"] = run_folder(
            args.dataset,
            manifest["scenario_folders"]["S4"],
            args.out / "runs" / "S4_template",
            template,
        )

    s5 = runs["S5"]
    results = {
        "dataset_placeholders": manifest.get("placeholders_present"),
        "authorship": manifest.get("authorship"),
        "risk_confusion": risk_confusion(runs, manifest),
        "passages": passage_metrics(s5, manifest),
        "status": status_accuracy(runs, manifest),
        "ai_on_graded_files": {
            f: r["scores"]["ai_generated_probability"] for f, r in s5["reports"].items()
        },
    }
    print("ablations")
    with tempfile.TemporaryDirectory() as tmp:
        cfg_path = Path(tmp) / "no_template_masks.yaml"
        cfg_path.write_text("masks:\n  min_docs_assessable: 100000\n", encoding="utf-8")
        print("running S5 without template masks")
        no_mask = run_folder(
            args.dataset, None, args.out / "runs" / "S5_no_template_masks", config=cfg_path
        )
    results["no_template_masks_risk"] = risk_confusion({"S5": no_mask}, manifest)["S5"]
    results["pair_level"] = ablation_metrics(args.dataset, s5, no_mask)
    print("asr")
    results["asr"] = asr_wer(args.dataset, manifest)
    cfg = load_engine_config()
    if not args.skip_sweep:
        print("threshold sweep")
        results["threshold_sweep"] = sweep(ROOT / "data_raw" / "calibration", cfg)
    if not args.skip_ai:
        print("ai reference set")
        results["ai_reference"] = evaluate_ai(ROOT, cfg)
    results["elapsed_s"] = round(time.time() - started, 1)
    (args.out / "metrics.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    rc = results["risk_confusion"]
    print(f"\nrisk accuracy S5 {rc['S5']['accuracy']} · all runs {rc['all_runs']['accuracy']}")
    print(
        f"pair-level engine {results['pair_level']['engine']['precision']}/"
        f"{results['pair_level']['engine']['recall']} (P/R)"
    )
    print(f"written {args.out / 'metrics.json'}")


if __name__ == "__main__":
    main()
