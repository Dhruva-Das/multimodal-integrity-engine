"""Score the AI detector on a held-out human/AI reference set (not the graded files)."""

from __future__ import annotations

import json
from pathlib import Path

from config.engine_config import EngineConfig
from evaluation.metrics import auroc, prf
from services.ai_detection.classifier import get_classifier


def _strip_header(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        end = lines.index("---", 1)
        lines = lines[end + 1 :]
    return "\n".join(lines).strip()


def pipeline_text(text: str) -> str:
    """The exact text the pipeline would give the detector: segmented, unmasked prose only."""
    from config.engine_config import SegmentConfig
    from services.ai_detection.text_selection import assessable_prose
    from services.external.text_document import document_from_text

    return assessable_prose(document_from_text("ref", text, {}, SegmentConfig()))


def load_reference(root: Path) -> list[dict]:
    items = []
    manifest = root / "data_raw" / "ai_ref" / "manifest.jsonl"
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            path = root / row["path"]
            if path.exists():
                items.append(
                    {
                        "id": row["id"],
                        "label": row["label"],
                        "set": row.get("part", "mage"),
                        "text": pipeline_text(
                            _strip_header(path.read_text(encoding="utf-8", errors="replace"))
                        ),
                    }
                )
    domain = root / "evaluation" / "ai_ref_domain"
    for label, folder in ((0, "human"), (1, "ai")):
        for path in sorted((domain / folder).glob("*.md")):
            items.append(
                {
                    "id": path.stem,
                    "label": label,
                    "set": "in_domain",
                    "text": pipeline_text(
                        _strip_header(path.read_text(encoding="utf-8", errors="replace"))
                    ),
                }
            )
    return items


def evaluate_ai(root: Path, cfg: EngineConfig) -> dict:
    """AUROC of the classifier, the zero-shot criterion and their calibrated combination.

    The combiner was fitted on this same reference set, so its in-sample AUROC is
    optimistic; the cross-validated figure from calibration is reported next to it.
    """
    from services.ai_detection.combiner import load_calibration
    from services.ai_detection.zero_shot import get_zero_shot

    items = load_reference(root)
    if not items:
        return {"note": "no AI reference data found"}
    clf = get_classifier(cfg.ai.classifier, cfg.ai.window_tokens, cfg.ai.stride)
    calibration = load_calibration()
    zs = get_zero_shot(cfg.ai.zero_shot_model) if calibration else None
    for it in items:
        it["classifier"] = round(clf.score(it["text"]), 4)
        if zs is not None:
            crit, tokens = zs.criterion(it["text"])
            it["criterion"] = round(crit, 3)
            it["combined"] = round(calibration.combined(it["classifier"], crit, tokens), 4)
    labels = [i["label"] for i in items]
    out: dict = {"n": len(items), "positives": sum(labels)}
    signals = ["classifier"] + (["criterion", "combined"] if zs is not None else [])
    for sig in signals:
        out[f"auroc_{sig}"] = auroc([i[sig] for i in items], labels)
        for subset in sorted({i["set"] for i in items}):
            sub = [i for i in items if i["set"] == subset]
            out[f"auroc_{sig}_{subset}"] = auroc([i[sig] for i in sub], [i["label"] for i in sub])
    if calibration:
        out["combined_cv_auroc_from_calibration"] = calibration.meta.get("combined_cv_auroc")
    cut = cfg.ai.band_elevated / 100
    for sig in ("classifier", "combined"):
        if sig not in signals:
            continue
        tp = sum(1 for i in items if i["label"] == 1 and i[sig] >= cut)
        fp = sum(1 for i in items if i["label"] == 0 and i[sig] >= cut)
        fn = sum(1 for i in items if i["label"] == 1 and i[sig] < cut)
        out[f"{sig}_at_elevated_{cut}"] = prf(tp, fp, fn)
    out["scores"] = [{k: i.get(k) for k in ("id", "set", "label", *signals)} for i in items]
    return out
