"""
Base recommender model with shared training infrastructure.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Sequence

import numpy as np

from src.features import (
    FeatureEncoder,
    build_user_features,
    build_item_features,
    build_user_item_pair_features,
)
from src.split import Event


class TrainableRecommender(ABC):
    feature_encoder: FeatureEncoder
    user_features: dict[str, dict[str, float]]
    item_features: dict[str, dict[str, float]]

    def __init__(self):
        self.feature_encoder = FeatureEncoder()
        self.user_features = {}
        self.item_features = {}

    def build_features(
        self,
        train_events: list[Event],
        item_scores: dict[str, float] | None = None,
    ):
        self.user_features = build_user_features(train_events)
        self.item_features = build_item_features(train_events, item_scores=item_scores)

    def _encode_user_item_pair(
        self,
        user_id: str,
        item_id: str,
    ) -> np.ndarray:
        vector = build_user_item_pair_features(
            user_id, item_id, self.user_features, self.item_features
        )
        return np.array([vector], dtype=np.float64)

    def _encode_multiple_pairs(
        self,
        user_id: str,
        item_ids: Sequence[str],
    ) -> np.ndarray:
        vectors = [
            build_user_item_pair_features(
                user_id, item_id, self.user_features, self.item_features
            )
            for item_id in item_ids
        ]
        return np.array(vectors, dtype=np.float64)

    @abstractmethod
    def fit(
        self,
        train_events: list[Event],
        item_scores: dict[str, float] | None = None,
    ): ...

    @abstractmethod
    def predict_score(
        self,
        user_id: str,
        item_id: str,
    ) -> float: ...

    def recommend(
        self,
        items: Sequence[str],
        k: int,
        user_id: Optional[str] = None,
    ) -> list[str]:
        if user_id is None or user_id not in self.user_features:
            return list(items[:k])

        scored = [(item_id, self.predict_score(user_id, item_id)) for item_id in items]
        scored.sort(key=lambda x: x[1], reverse=True)
        return [item_id for item_id, _ in scored[:k]]
