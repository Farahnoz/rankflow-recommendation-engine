"""
Gradient Boosting recommender model.

Trains a binary classifier on user-item pair features using
scikit-learn's HistGradientBoostingClassifier (fast, handles
missing values natively).
"""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from src.models.base import TrainableRecommender
from src.split import Event


class GBDTRecommender(TrainableRecommender):
    def __init__(
        self,
        max_iter: int = 100,
        max_depth: int | None = 3,
        learning_rate: float = 0.1,
        random_state: int = 42,
    ):
        super().__init__()
        self._model: HistGradientBoostingClassifier | None = None
        self._max_iter = max_iter
        self._max_depth = max_depth
        self._learning_rate = learning_rate
        self._random_state = random_state

    def fit(
        self,
        train_events: list[Event],
        item_scores: dict[str, float] | None = None,
    ):
        self.build_features(train_events, item_scores=item_scores)

        user_item_pairs_seen: set[tuple[str, str]] = set()
        X_rows: list[np.ndarray] = []
        y: list[int] = []

        for event in train_events:
            pair = (event.user_id, event.item_id)
            if pair in user_item_pairs_seen:
                continue
            user_item_pairs_seen.add(pair)

            vector = self._encode_user_item_pair(event.user_id, event.item_id)
            X_rows.append(vector[0])
            y.append(1)

        if not X_rows:
            self._model = None
            return

        X = np.array(X_rows, dtype=np.float64)
        self.feature_encoder.fit(X)
        X_scaled = self.feature_encoder.transform(X)

        self._model = HistGradientBoostingClassifier(
            max_iter=self._max_iter,
            max_depth=self._max_depth,
            learning_rate=self._learning_rate,
            random_state=self._random_state,
        )
        self._model.fit(X_scaled, y)

    def predict_score(
        self,
        user_id: str,
        item_id: str,
    ) -> float:
        if self._model is None:
            return 0.0

        vector = self._encode_user_item_pair(user_id, item_id)
        X_scaled = self.feature_encoder.transform(vector)

        proba = self._model.predict_proba(X_scaled)
        if proba.shape[1] > 1:
            return float(proba[0, 1])
        return float(proba[0, 0])
