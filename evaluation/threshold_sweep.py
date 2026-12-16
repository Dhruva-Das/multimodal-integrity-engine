"""Sweep the paraphrase threshold on labelled sentence pairs (never the graded set).

Each pair is labelled with the engine's own rule while the cosine cut-off moves;
a pair counts as "flagged" when the label is counted (verbatim/near/paraphrase).
"""

from __future__ import annotations

import json
from pathlib import Path

from config.engine_config import EngineConfig
from evaluation.metrics import prf
from services.matching.labeler import label_pair
from services.normalization.match_text import normalize_for_matching
from services.representation.encoder import get_encoder
from utils.text_metrics import containment, lev_ratio, word_ngrams

TAUS = [round(0.60 + 0.025 * i, 3) for i in range(15)]


def load_pairs(calib_dir: Path) -> list[dict]:
    pairs = []
    for path in sorted(calib_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if (
                isinstance(row.get("a"), str)
                and isinstance(row.get("b"), str)
                and row.get("label") in (0, 1)
            ):
                pairs.append({**row, "set": path.stem})
    return pairs


def sweep(calib_dir: Path, cfg: EngineConfig) -> dict:
    pairs = load_pairs(calib_dir)
    if not pairs:
        return {"note": f"no calibration pairs in {calib_dir}"}
    enc = get_encoder(cfg.embedder.name)
    va = enc.encode([p["a"] for p in pairs])
    vb = enc.encode([p["b"] for p in pairs])
    feats = []
    for p, a, b in zip(pairs, va, vb, strict=True):
        ma, mb = normalize_for_matching(p["a"]), normalize_for_matching(p["b"])
        cont = containment(word_ngrams(ma.split(), 3), word_ngrams(mb.split(), 3))
        feats.append(
            (float(a @ b), cont, lev_ratio(ma, mb), len(p["a"].split()), p["label"], p["set"])
        )

    results = []
    for tau in TAUS:
        th = cfg.model_thresholds.model_copy(update={"sent_paraphrase": tau})
        row = {"tau": tau}
        for subset in ["all", "semantic_only", *sorted({f[5] for f in feats})]:
            tp = fp = fn = 0
            for cos, cont, lev, n, y, s in feats:
                # semantic_only: pairs with little shared wording, where the cosine
                # threshold is what actually decides (lexical labels ignore tau)
                if subset == "semantic_only" and cont >= 0.5:
                    continue
                if subset not in ("all", "semantic_only") and s != subset:
                    continue
                label = label_pair(cos, 0.0, cont, lev, th, cfg.lexical, n)
                pred = label is not None and label.counted
                tp += pred and y == 1
                fp += pred and y == 0
                fn += (not pred) and y == 1
            row[subset] = prf(tp, fp, fn)
        results.append(row)
    best = max(results, key=lambda r: r["semantic_only"]["f0_5"])
    return {
        "pairs": len(pairs),
        "by_set": {s: sum(1 for f in feats if f[5] == s) for s in {f[5] for f in feats}},
        "sweep": results,
        "semantic_only_pairs": sum(1 for f in feats if f[1] < 0.5),
        "best_tau_by_f0_5_semantic_only": best["tau"],
        "current_tau": cfg.model_thresholds.sent_paraphrase,
    }
