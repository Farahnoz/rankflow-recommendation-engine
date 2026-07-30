"""
Ranking metrics for offline evaluation.

Precision@K, Recall@K, NDCG@K, and average computation helpers.
"""

from __future__ import annotations

import math
from typing import Sequence


def precision_at_k(
    recommended: Sequence[str],
    relevant: set[str],
    k: int,
) -> float:
    if k <= 0:
        return 0.0
    top_k = recommended[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for item in top_k if item in relevant)
    return hits / k


def recall_at_k(
    recommended: Sequence[str],
    relevant: set[str],
    k: int,
) -> float:
    if k <= 0 or not relevant:
        return 0.0
    top_k = recommended[:k]
    hits = sum(1 for item in top_k if item in relevant)
    return hits / len(relevant)


def dcg_at_k(
    recommended: Sequence[str],
    relevant: set[str],
    k: int,
) -> float:
    top_k = recommended[:k]
    result = 0.0
    for i, item in enumerate(top_k):
        if item in relevant:
            rank = i + 1
            result += 1.0 / math.log2(rank + 1)
    return result


def idcg_at_k(
    relevant: set[str],
    k: int,
) -> float:
    count = min(len(relevant), k)
    if count == 0:
        return 0.0
    result = 0.0
    for i in range(count):
        rank = i + 1
        result += 1.0 / math.log2(rank + 1)
    return result


def ndcg_at_k(
    recommended: Sequence[str],
    relevant: set[str],
    k: int,
) -> float:
    ideal = idcg_at_k(relevant, k)
    if ideal == 0.0:
        return 0.0
    return dcg_at_k(recommended, relevant, k) / ideal


def average_metric(
    scores: list[float],
) -> float:
    if not scores:
        return 0.0
    return sum(scores) / len(scores)
