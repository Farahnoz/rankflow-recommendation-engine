"""
Collaborative Filtering recommender model (SVD-based).

Builds a user-item interaction matrix from training events and
factorizes it using scikit-learn's TruncatedSVD to predict
user-item affinity scores.
"""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
from sklearn.decomposition import TruncatedSVD

from src.models.base import TrainableRecommender
from src.split import Event


class SVDRecommender(TrainableRecommender):
    def __init__(
        self,
        n_factors: int = 20,
        n_iter: int = 10,
        random_state: int = 42,
    ):
        super().__init__()
        self._model: TruncatedSVD | None = None
        self._n_factors = n_factors
        self._n_iter = n_iter
        self._random_state = random_state

        self._user_index: dict[str, int] = {}
        self._item_index: dict[str, int] = {}
        self._index_user: dict[int, str] = {}
        self._index_item: dict[int, str] = {}
        self._user_matrix: np.ndarray | None = None
        self._item_matrix: np.ndarray | None = None
        self._global_mean: float = 0.0
        self._user_biases: dict[str, float] = {}
        self._item_biases: dict[str, float] = {}

    def fit(
        self,
        train_events: list[Event],
        item_scores: dict[str, float] | None = None,
    ):
        self.build_features(train_events, item_scores=item_scores)

        unique_users = sorted({e.user_id for e in train_events})
        unique_items = sorted({e.item_id for e in train_events})

        if not unique_users or not unique_items:
            self._model = None
            return

        self._user_index = {u: i for i, u in enumerate(unique_users)}
        self._item_index = {i: j for j, i in enumerate(unique_items)}
        self._index_user = {i: u for u, i in self._user_index.items()}
        self._index_item = {j: i for i, j in self._item_index.items()}

        n_users = len(unique_users)
        n_items = len(unique_items)
        matrix = np.zeros((n_users, n_items), dtype=np.float64)

        interaction_count = 0
        for event in train_events:
            ui = self._user_index[event.user_id]
            ii = self._item_index[event.item_id]
            matrix[ui, ii] = 1.0
            interaction_count += 1

        self._global_mean = float(np.mean(matrix))

        user_means = np.mean(matrix, axis=1)
        item_means = np.mean(matrix, axis=0)
        self._user_biases = {
            u: float(user_means[i]) - self._global_mean
            for u, i in self._user_index.items()
        }
        self._item_biases = {
            i: float(item_means[j]) - self._global_mean
            for i, j in self._item_index.items()
        }

        n_components = min(self._n_factors, min(n_users, n_items) - 1)
        if n_components < 1:
            self._model = None
            return

        self._model = TruncatedSVD(
            n_components=n_components,
            n_iter=self._n_iter,
            random_state=self._random_state,
        )
        self._user_matrix = self._model.fit_transform(matrix)
        self._item_matrix = self._model.components_.T

    def predict_score(
        self,
        user_id: str,
        item_id: str,
    ) -> float:
        if (
            self._model is None
            or self._user_matrix is None
            or self._item_matrix is None
        ):
            return 0.0

        if user_id not in self._user_index or item_id not in self._item_index:
            return self._global_mean

        ui = self._user_index[user_id]
        ii = self._item_index[item_id]

        pred = self._global_mean
        pred += self._user_biases.get(user_id, 0.0)
        pred += self._item_biases.get(item_id, 0.0)

        pred += float(np.dot(self._user_matrix[ui, :], self._item_matrix[ii, :]))

        return max(0.0, min(1.0, pred))

    def recommend(
        self,
        items: Sequence[str],
        k: int,
        user_id: Optional[str] = None,
    ) -> list[str]:
        if user_id is None or user_id not in self._user_index:
            return list(items[:k])

        return super().recommend(items, k, user_id=user_id)
