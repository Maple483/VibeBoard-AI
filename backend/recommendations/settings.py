from dataclasses import dataclass, field

DAY = 24 * 60 * 60


@dataclass(frozen=True)
class RecommendationSettings:
    weights: dict[str, float] = field(default_factory=lambda: {
        "save": 5.0,
        "like": 3.0,
        "similar_click": 0.8,
        "tutorial_click": 0.7,
        "detail_view": 0.4,
    })
    half_life_days: float = 21
    history_days: int = 120
    seen_days: int = 7
    behavior_share: float = 0.82
    full_signal_weight: float = 3.0
    gallery_personalized_per_ten: tuple[int, ...] = (8, 6, 4, 2)
    duplicate_similarity: float = 0.82
    duplicate_penalty: float = 0.28
    category_penalty: float = 0.045
    explanation_similarity: float = 0.45


DEFAULTS = RecommendationSettings()
