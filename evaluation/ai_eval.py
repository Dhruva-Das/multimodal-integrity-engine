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
                        "text": _strip_header(path.read_text(encoding="utf-8", errors="replace")),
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
                    "text": _strip_header(path.read_text(encoding="utf-8", errors="replace")),
                }
            )
    return items


def evaluate_ai(root: Path, cfg: EngineConfig) -> dict:
    items = load_reference(root)
    if not items:
        return {"note": "no AI reference data found"}
    clf = get_classifier(cfg.ai.classifier, cfg.ai.window_tokens, cfg.ai.stride)
    for it in items:
        it["score"] = round(clf.score(it["text"]), 4)
    out = {
        "n": len(items),
        "overall_auroc": auroc([i["score"] for i in items], [i["label"] for i in items]),
    }
    for subset in sorted({i["set"] for i in items}):
        sub = [i for i in items if i["set"] == subset]
        out[f"auroc_{subset}"] = auroc([i["score"] for i in sub], [i["label"] for i in sub])
    cut = cfg.ai.band_elevated / 100
    tp = sum(1 for i in items if i["label"] == 1 and i["score"] >= cut)
    fp = sum(1 for i in items if i["label"] == 0 and i["score"] >= cut)
    fn = sum(1 for i in items if i["label"] == 1 and i["score"] < cut)
    out[f"at_elevated_cutoff_{cut}"] = prf(tp, fp, fn)
    out["scores"] = [{k: i[k] for k in ("id", "set", "label", "score")} for i in items]
    return out
