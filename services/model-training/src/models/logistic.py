"""
Logistic Regression recommender model.

Trains a binary classifier on user-item pair features to predict
interaction probability. Uses scikit-learn's LogisticRegression.
"""

from __future__ import annotations

import random as _random

import numpy as np
from sklearn.linear_model import LogisticRegression

from src.models.base import TrainableRecommender
from src.split import Event


class LogisticRecommender(TrainableRecommender):
    def __init__(
        self,
        C: float = 1.0,
        max_iter: int = 1000,
        random_state: int = 42,
        negative_ratio: float = 1.0,
    ):
        super().__init__()
        self._model: LogisticRegression | None = None
        self._C = C
        self._max_iter = max_iter
        self._random_state = random_state
        self._negative_ratio = negative_ratio

    def fit(
        self,
        train_events: list[Event],
        item_scores: dict[str, float] | None = None,
    ):
        self.build_features(train_events, item_scores=item_scores)

        seen_pairs: set[tuple[str, str]] = set()
        X_rows: list[np.ndarray] = []
        y: list[int] = []

        for event in train_events:
            pair = (event.user_id, event.item_id)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            vector = self._encode_user_item_pair(event.user_id, event.item_id)
            X_rows.append(vector[0])
            y.append(1)

        if not X_rows:
            self._model = None
            return

        users = list({e.user_id for e in train_events})
        items = list({e.item_id for e in train_events})

        rng = _random.Random(self._random_state)
        num_negatives = max(1, int(len(X_rows) * self._negative_ratio))
        neg_added = 0
        attempts = 0
        max_attempts = num_negatives * 10

        while neg_added < num_negatives and attempts < max_attempts:
            attempts += 1
            u = rng.choice(users)
            i = rng.choice(items)
            if (u, i) not in seen_pairs:
                seen_pairs.add((u, i))
                vector = self._encode_user_item_pair(u, i)
                X_rows.append(vector[0])
                y.append(0)
                neg_added += 1

        X = np.array(X_rows, dtype=np.float64)
        y_arr = np.array(y)

        self.feature_encoder.fit(X)
        X_scaled = self.feature_encoder.transform(X)

        self._model = LogisticRegression(
            C=self._C,
            max_iter=self._max_iter,
            random_state=self._random_state,
        )
        self._model.fit(X_scaled, y_arr)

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
