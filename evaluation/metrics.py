"""Metric helpers for the evaluation harness (no sklearn needed)."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from services.normalization.match_text import normalize_for_matching


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    f05 = 1.25 * p * r / (0.25 * p + r) if p + r else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(p, 3),
        "recall": round(r, 3),
        "f1": round(f1, 3),
        "f0_5": round(f05, 3),
    }


def confusion(pairs: list[tuple[str, str]], labels: list[str]) -> dict:
    """pairs = (expected, predicted) -> nested counts plus accuracy."""
    table = {e: {p: 0 for p in labels} for e in labels}
    for exp, pred in pairs:
        table.setdefault(exp, {p: 0 for p in labels})
        table[exp][pred] = table[exp].get(pred, 0) + 1
    correct = sum(1 for e, p in pairs if e == p)
    return {
        "matrix": table,
        "accuracy": round(correct / len(pairs), 3) if pairs else 0.0,
        "n": len(pairs),
    }


def pair_level(doc_ids: list[str], positives: set[frozenset], flagged: set[frozenset]) -> dict:
    tp = fp = fn = tn = 0
    errors = []
    for a, b in combinations(sorted(doc_ids), 2):
        key = frozenset((a, b))
        truth, pred = key in positives, key in flagged
        tp += truth and pred
        fp += pred and not truth
        fn += truth and not pred
        tn += not truth and not pred
        if truth != pred:
            errors.append({"pair": sorted(key), "expected": truth, "predicted": pred})
    return {**prf(tp, fp, fn), "tn": tn, "errors": errors}


def _tokens(text: str) -> Counter:
    return Counter(normalize_for_matching(text).split())


def span_overlap(truth_text: str, predicted_texts: list[str]) -> dict:
    """Word-level recall / precision of predicted passages against a ground-truth span."""
    truth = _tokens(truth_text)
    pred = _tokens(" ".join(predicted_texts))
    hit = sum((truth & pred).values())
    recall = hit / sum(truth.values()) if truth else 0.0
    precision = hit / sum(pred.values()) if pred else 0.0
    return {
        "recall": round(recall, 3),
        "precision": round(precision, 3),
        "truth_words": sum(truth.values()),
        "predicted_words": sum(pred.values()),
    }


def auroc(scores: list[float], labels: list[int]) -> float | None:
    """Mann-Whitney U formulation: P(score of a positive > score of a negative)."""
    pos = [s for s, y in zip(scores, labels, strict=True) if y == 1]
    neg = [s for s, y in zip(scores, labels, strict=True) if y == 0]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return round(wins / (len(pos) * len(neg)), 3)
