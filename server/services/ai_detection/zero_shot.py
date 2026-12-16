"""Fast-DetectGPT analytic criterion (Bao et al., ICLR 2024) with one small LM.

For each token we compare the log-probability of the token actually written
with what the model expects on average at that position:

    crit = (sum log p(x_t) - sum mu_t) / sqrt(sum sigma_t^2)
    mu_t = sum_j p_j log p_j,   sigma_t^2 = sum_j p_j (log p_j)^2 - mu_t^2

Machine text sits unusually close to the model's own expectations, so it
scores high. It needs no training and is independent of the supervised
classifier, which is why it is useful as a second opinion. The same model
is used for "sampling" and scoring, which needs only one forward pass.
"""

from __future__ import annotations

import logging
import math
from functools import cached_property
from threading import Lock

from config import settings

logger = logging.getLogger(__name__)
_INSTANCES: dict[str, ZeroShotScorer] = {}
_LOCK = Lock()


class ZeroShotScorer:
    def __init__(self, name: str, max_tokens: int = 1024):
        self.name = name
        self.max_tokens = max_tokens

    @cached_property
    def tokenizer(self):
        from transformers import AutoTokenizer

        return AutoTokenizer.from_pretrained(
            self.name, cache_dir=str(settings.MODEL_CACHE_DIR / "hf")
        )

    @cached_property
    def model(self):
        import torch
        from transformers import AutoModelForCausalLM

        logger.info("loading zero-shot scorer %s", self.name)
        model = AutoModelForCausalLM.from_pretrained(
            self.name, cache_dir=str(settings.MODEL_CACHE_DIR / "hf"), torch_dtype=torch.float32
        )
        model.eval()
        return model

    def criterion(self, text: str) -> tuple[float, int]:
        """Returns (criterion, tokens scored)."""
        import torch

        ids = self.tokenizer(
            text, return_tensors="pt", truncation=True, max_length=self.max_tokens
        )["input_ids"]
        if ids.shape[1] < 3:
            return 0.0, int(ids.shape[1])
        with torch.inference_mode():
            logits = self.model(ids).logits[:, :-1].float()
        labels = ids[:, 1:]
        log_probs = torch.log_softmax(logits, dim=-1)
        probs = log_probs.exp()
        ll = log_probs.gather(-1, labels.unsqueeze(-1)).squeeze(-1)
        mean_ref = (probs * log_probs).sum(-1)
        var_ref = (probs * log_probs.pow(2)).sum(-1) - mean_ref.pow(2)
        crit = (ll.sum() - mean_ref.sum()) / torch.sqrt(var_ref.sum().clamp_min(1e-6))
        return float(crit), int(labels.shape[1])


def get_zero_shot(name: str, max_tokens: int = 1024) -> ZeroShotScorer:
    with _LOCK:
        if name not in _INSTANCES:
            _INSTANCES[name] = ZeroShotScorer(name, max_tokens)
        return _INSTANCES[name]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(min(x, 50.0), -50.0)))
