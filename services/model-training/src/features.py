"""
Feature engineering for recommendation models.

Transforms raw events into user features, item features,
and user-item interaction features for model training.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import DefaultDict

import numpy as np
from sklearn.preprocessing import StandardScaler

from src.split import Event


UserFeatureVector = dict[str, float]
ItemFeatureVector = dict[str, float]


def build_user_features(
    train_events: list[Event],
    reference_time: datetime | None = None,
) -> dict[str, UserFeatureVector]:
    ref = reference_time or datetime.now(timezone.utc)

    user_counts: DefaultDict[str, Counter] = defaultdict(Counter)
    user_last_seen: dict[str, datetime] = {}

    for event in train_events:
        user_counts[event.user_id][event.event_type] += 1
        if (
            event.user_id not in user_last_seen
            or event.timestamp > user_last_seen[event.user_id]
        ):
            user_last_seen[event.user_id] = event.timestamp

    features: dict[str, UserFeatureVector] = {}
    for user_id in user_counts:
        counts = user_counts[user_id]
        last_seen = user_last_seen.get(user_id, ref)
        hours_since = (ref - last_seen).total_seconds() / 3600.0

        features[user_id] = {
            "total_events": float(sum(counts.values())),
            "view_count": float(counts.get("item_view", 0)),
            "favorite_count": float(counts.get("favorite", 0)),
            "purchase_count": float(counts.get("purchase", 0)),
            "contact_count": float(counts.get("seller_contact", 0)),
            "unique_event_types": float(len(counts)),
            "hours_since_last_event": max(0.0, hours_since),
        }

    return features


def build_item_features(
    train_events: list[Event],
    item_scores: dict[str, float] | None = None,
    reference_time: datetime | None = None,
) -> dict[str, ItemFeatureVector]:
    ref = reference_time or datetime.now(timezone.utc)

    item_counts: DefaultDict[str, Counter] = defaultdict(Counter)
    item_last_seen: dict[str, datetime] = {}

    for event in train_events:
        item_counts[event.item_id][event.event_type] += 1
        if (
            event.item_id not in item_last_seen
            or event.timestamp > item_last_seen[event.item_id]
        ):
            item_last_seen[event.item_id] = event.timestamp

    features: dict[str, ItemFeatureVector] = {}
    for item_id in item_counts:
        counts = item_counts[item_id]
        last_seen = item_last_seen.get(item_id, ref)
        hours_since = (ref - last_seen).total_seconds() / 3600.0
        popularity = (item_scores or {}).get(item_id, 0.0)

        features[item_id] = {
            "view_count": float(counts.get("item_view", 0)),
            "favorite_count": float(counts.get("favorite", 0)),
            "purchase_count": float(counts.get("purchase", 0)),
            "contact_count": float(counts.get("seller_contact", 0)),
            "total_events": float(sum(counts.values())),
            "hours_since_last_event": max(0.0, hours_since),
            "popularity_score": popularity,
        }

    return features


def build_user_item_pair_features(
    user_id: str,
    item_id: str,
    user_features: dict[str, UserFeatureVector],
    item_features: dict[str, ItemFeatureVector],
) -> list[float]:
    uf = user_features.get(user_id, {})
    itf = item_features.get(item_id, {})

    pair = [
        uf.get("total_events", 0),
        uf.get("view_count", 0),
        uf.get("favorite_count", 0),
        uf.get("purchase_count", 0),
        uf.get("contact_count", 0),
        uf.get("unique_event_types", 0),
        uf.get("hours_since_last_event", 0),
        itf.get("view_count", 0),
        itf.get("favorite_count", 0),
        itf.get("purchase_count", 0),
        itf.get("contact_count", 0),
        itf.get("total_events", 0),
        itf.get("hours_since_last_event", 0),
        itf.get("popularity_score", 0),
    ]

    return pair


FEATURE_NAMES = [
    "user_total_events",
    "user_view_count",
    "user_favorite_count",
    "user_purchase_count",
    "user_contact_count",
    "user_unique_event_types",
    "user_hours_since_last_event",
    "item_view_count",
    "item_favorite_count",
    "item_purchase_count",
    "item_contact_count",
    "item_total_events",
    "item_hours_since_last_event",
    "item_popularity_score",
]


class FeatureEncoder:
    def __init__(self):
        self._scaler: StandardScaler | None = None
        self._fitted = False

    def fit(self, X: np.ndarray):
        self._scaler = StandardScaler()
        self._scaler.fit(X)
        self._fitted = True

    def transform(self, X: np.ndarray) -> np.ndarray:
        if not self._fitted or self._scaler is None:
            return X
        return self._scaler.transform(X)

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        self.fit(X)
        return self.transform(X)
