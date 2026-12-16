"""Fit the AI-score combiner on the held-out reference set.

    python scripts/calibrate_ai.py

Scores every reference document with the classifier and the zero-shot
criterion, fits two small logistic regressions (combined, and zero-shot alone),
reports 5-fold cross-validated AUROC for each signal and writes the weights to
server/config/ai_calibration.json. The graded sample files are never used here.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT)]
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from config.engine_config import EngineConfig  # noqa: E402
from evaluation.ai_eval import load_reference  # noqa: E402
from evaluation.metrics import auroc  # noqa: E402
from services.ai_detection.classifier import get_classifier  # noqa: E402
from services.ai_detection.combiner import CALIBRATION_PATH, features  # noqa: E402
from services.ai_detection.zero_shot import get_zero_shot  # noqa: E402


def fit_logistic(
    x: np.ndarray, y: np.ndarray, l2: float = 0.1, steps: int = 5000
) -> tuple[np.ndarray, float]:
    mean, std = x.mean(0), x.std(0) + 1e-9
    z = (x - mean) / std
    w, b = np.zeros(z.shape[1]), 0.0
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(z @ w + b)))
        w -= 0.1 * (z.T @ (p - y) / len(y) + l2 * w)
        b -= 0.1 * float(np.mean(p - y))
    # fold the standardisation back into the weights
    return w / std, b - float(np.sum(w * mean / std))


def predict(x: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    return 1 / (1 + np.exp(-(x @ w + b)))


def cv_auroc(x: np.ndarray, y: np.ndarray, folds: int = 5, seed: int = 0) -> float:
    idx = np.random.default_rng(seed).permutation(len(y))
    scores = np.zeros(len(y))
    for k in range(folds):
        test = idx[k::folds]
        train = np.setdiff1d(idx, test)
        w, b = fit_logistic(x[train], y[train])
        scores[test] = predict(x[test], w, b)
    return auroc(scores.tolist(), y.astype(int).tolist())


def main() -> None:
    cfg = EngineConfig()
    items = load_reference(ROOT)
    clf = get_classifier(cfg.ai.classifier, cfg.ai.window_tokens, cfg.ai.stride)
    zs = get_zero_shot(cfg.ai.zero_shot_model)
    rows, labels = [], []
    for i, it in enumerate(items, start=1):
        p = clf.score(it["text"])
        crit, tokens = zs.criterion(it["text"])
        rows.append(features(p, crit, tokens))
        labels.append(it["label"])
        print(f"{i:3d}/{len(items)} {it['id']:<8} label={it['label']} clf={p:.3f} crit={crit:+.2f}")
    x, y = np.array(rows), np.array(labels, dtype=float)

    w, b = fit_logistic(x, y)
    zw, zb = fit_logistic(x[:, [1]], y)
    report = {
        "classifier_only_auroc": auroc(x[:, 0].tolist(), y.astype(int).tolist()),
        "zero_shot_only_auroc": auroc(x[:, 1].tolist(), y.astype(int).tolist()),
        "combined_cv_auroc": cv_auroc(x, y),
    }
    CALIBRATION_PATH.write_text(
        json.dumps(
            {
                "combined": {
                    "w": [round(float(v), 6) for v in w],
                    "b": round(b, 6),
                    "features": ["logit(classifier)", "zero_shot_criterion"],
                },
                "zero_shot": {"w": round(float(zw[0]), 6), "b": round(zb, 6)},
                "meta": {
                    "n": len(y),
                    "positives": int(y.sum()),
                    "classifier": cfg.ai.classifier,
                    "zero_shot_model": cfg.ai.zero_shot_model,
                    **report,
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))
    print(f"written {CALIBRATION_PATH}")


if __name__ == "__main__":
    main()
