"""
Model artifact serialization.

Pickles trained recommender objects to disk for later loading
by the ranking API.
"""

from __future__ import annotations

import os
import pickle
from datetime import datetime, timezone

from src.models.base import TrainableRecommender


ARTIFACTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "artifacts",
)


def artifact_path(model_name: str, version_tag: str) -> str:
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    return os.path.join(ARTIFACTS_DIR, f"{model_name}__{version_tag}.pkl")


def save_artifact(
    recommender: TrainableRecommender,
    model_name: str,
    version_tag: str,
) -> str:
    path = artifact_path(model_name, version_tag)
    with open(path, "wb") as f:
        pickle.dump(recommender, f)
    return path


def load_artifact(path: str) -> TrainableRecommender:
    with open(path, "rb") as f:
        obj = pickle.load(f)
    if not isinstance(obj, TrainableRecommender):
        raise TypeError(f"Expected TrainableRecommender, got {type(obj).__name__}")
    return obj


def generate_version_tag(model_name: str) -> str:
    now = datetime.now(timezone.utc)
    return f"{model_name}__v{now.strftime('%Y%m%d_%H%M%S')}"
