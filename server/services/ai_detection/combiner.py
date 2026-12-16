"""Combine the classifier and the zero-shot criterion into one probability.

Weights come from scripts/calibrate_ai.py, fitted with logistic regression on
a held-out human/AI reference set (never the graded files) and stored in
config/ai_calibration.json together with their cross-validated AUROC.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from services.ai_detection.zero_shot import sigmoid

CALIBRATION_PATH = Path(__file__).resolve().parents[2] / "config" / "ai_calibration.json"


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def features(classifier_prob: float, criterion: float, tokens: int) -> list[float]:
    # Text length is deliberately not a feature: in the reference set the human and AI
    # halves differ in length by construction, so a length weight would learn the
    # dataset rather than the writing. `tokens` is kept in the signature for callers.
    del tokens
    return [logit(classifier_prob), criterion]


@dataclass
class Calibration:
    combined_w: list[float]
    combined_b: float
    zero_shot_w: float
    zero_shot_b: float
    meta: dict

    def combined(self, classifier_prob: float, criterion: float, tokens: int) -> float:
        x = features(classifier_prob, criterion, tokens)
        return sigmoid(
            sum(w * v for w, v in zip(self.combined_w, x, strict=True)) + self.combined_b
        )

    def zero_shot_prob(self, criterion: float) -> float:
        return sigmoid(self.zero_shot_w * criterion + self.zero_shot_b)


@lru_cache(maxsize=1)
def load_calibration(path: Path = CALIBRATION_PATH) -> Calibration | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return Calibration(
        data["combined"]["w"],
        data["combined"]["b"],
        data["zero_shot"]["w"],
        data["zero_shot"]["b"],
        data.get("meta", {}),
    )
