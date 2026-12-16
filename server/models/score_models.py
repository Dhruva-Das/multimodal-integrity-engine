from __future__ import annotations

from dataclasses import dataclass, field

from models.enums import AIBand, RiskLevel


@dataclass
class Coverage:
    total_words: int = 0
    excluded_words: dict[str, int] = field(default_factory=dict)  # mask label -> words
    assessable_words: int = 0
    peer_words: int = 0
    external_words: int = 0
    overall_words: int = 0
    by_label: dict[str, int] = field(default_factory=dict)

    def pct(self, words: int) -> float:
        return round(100 * words / self.assessable_words, 1) if self.assessable_words else 0.0

    @property
    def peer_pct(self) -> float:
        return self.pct(self.peer_words)

    @property
    def external_pct(self) -> float:
        return self.pct(self.external_words)

    @property
    def overall_pct(self) -> float:
        return self.pct(self.overall_words)

    @property
    def excluded_pct(self) -> float:
        total = sum(self.excluded_words.values())
        return round(100 * total / self.total_words, 1) if self.total_words else 0.0


@dataclass
class AIAssessment:
    band: AIBand
    probability: float | None  # 0-100, rounded to 5
    tokens_scored: int = 0
    classifier_score: float | None = None
    zero_shot_criterion: float | None = None
    zero_shot_prob: float | None = None
    model: str | None = None
    caveats: list[str] = field(default_factory=list)
    note: str | None = None


@dataclass
class RiskDecision:
    level: RiskLevel
    rationale: list[str] = field(default_factory=list)
