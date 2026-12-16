"""ModernBERT AI-text classifier (tabularisai/ai-text-detection, MIT).

Long documents are scored in overlapping 512-token windows and averaged,
weighted by window length. Class 1 is "AI-generated" per the model card.
"""

from __future__ import annotations

import logging
from functools import cached_property
from threading import Lock

import numpy as np

from config import settings

logger = logging.getLogger(__name__)
_INSTANCES: dict[str, AIClassifier] = {}
_LOCK = Lock()


class AIClassifier:
    def __init__(self, name: str, window_tokens: int = 512, stride: int = 384):
        self.name = name
        self.window_tokens = window_tokens
        self.overlap = max(window_tokens - stride, 0)

    @cached_property
    def tokenizer(self):
        from transformers import AutoTokenizer

        return AutoTokenizer.from_pretrained(
            self.name, cache_dir=str(settings.MODEL_CACHE_DIR / "hf")
        )

    @cached_property
    def model(self):
        import torch
        from transformers import AutoModelForSequenceClassification

        logger.info("loading AI detector %s", self.name)
        model = AutoModelForSequenceClassification.from_pretrained(
            self.name, cache_dir=str(settings.MODEL_CACHE_DIR / "hf")
        )
        model.eval()
        torch.set_grad_enabled(False)
        return model

    def count_tokens(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=False)["input_ids"])

    def score(self, text: str) -> float:
        """Probability in [0, 1] that the text is AI-generated."""
        import torch

        enc = self.tokenizer(
            text,
            truncation=True,
            max_length=self.window_tokens,
            stride=self.overlap,
            return_overflowing_tokens=True,
            padding=True,
            return_tensors="pt",
        )
        enc.pop("overflow_to_sample_mapping", None)
        with torch.inference_mode():
            logits = self.model(**enc).logits.float()
        probs = torch.softmax(logits, dim=-1)[:, 1].numpy()
        weights = enc["attention_mask"].sum(dim=1).numpy()
        return float(np.average(probs, weights=weights))


def get_classifier(name: str, window_tokens: int = 512, stride: int = 384) -> AIClassifier:
    with _LOCK:
        if name not in _INSTANCES:
            _INSTANCES[name] = AIClassifier(name, window_tokens, stride)
        return _INSTANCES[name]
