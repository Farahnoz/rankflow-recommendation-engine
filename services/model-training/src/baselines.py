"""
Baseline recommendation models for comparison.

- RandomBaseline: randomly orders items
- PopularityBaseline: orders by popularity score
"""

from __future__ import annotations

import random
from typing import Sequence


class RandomBaseline:
    def recommend(
        self,
        items: Sequence[str],
        k: int,
        rng: random.Random | None = None,
        user_id: str | None = None,
    ) -> list[str]:
        pool = list(items)
        rng = rng or random.Random()
        rng.shuffle(pool)
        return pool[:k]


class PopularityBaseline:
    def __init__(
        self,
        item_scores: dict[str, float] | None = None,
    ):
        self._item_scores = item_scores or {}

    def fit(self, item_scores: dict[str, float]):
        self._item_scores = dict(item_scores)

    def recommend(
        self,
        items: Sequence[str],
        k: int,
        user_id: str | None = None,
    ) -> list[str]:
        scored = sorted(
            ((item, self._item_scores.get(item, 0.0)) for item in items),
            key=lambda x: x[1],
            reverse=True,
        )
        return [item for item, _ in scored[:k]]
