"""
Offline evaluation: compare recommendation models against ground truth.

Computes Precision@K, Recall@K, NDCG@K for each user and averages them.
"""

from __future__ import annotations

from typing import Optional, Protocol, Sequence

from src.metrics import precision_at_k, recall_at_k, ndcg_at_k


K_VALUES = [1, 5, 10]


class Recommender(Protocol):
    def recommend(
        self,
        items: Sequence[str],
        k: int,
        user_id: Optional[str] = None,
    ) -> list[str]: ...


def evaluate_recommender(
    recommender: Recommender,
    user_train_interactions: dict[str, set[str]],
    user_test_interactions: dict[str, set[str]],
    all_item_ids: list[str],
    ks: list[int] | None = None,
) -> dict:
    if ks is None:
        ks = K_VALUES

    results: dict[int, dict[str, float]] = {
        k: {"precision": 0.0, "recall": 0.0, "ndcg": 0.0, "user_count": 0} for k in ks
    }
    user_count = 0

    for user_id in user_test_interactions:
        test_items = user_test_interactions[user_id]
        if not test_items:
            continue

        usable_items = [
            item
            for item in all_item_ids
            if item not in user_train_interactions.get(user_id, set())
        ]
        if not usable_items:
            continue

        recommended = recommender.recommend(usable_items, max(ks), user_id=user_id)

        for k in ks:
            prec = precision_at_k(recommended, test_items, k)
            rec = recall_at_k(recommended, test_items, k)
            ndcg = ndcg_at_k(recommended, test_items, k)
            results[k]["precision"] += prec
            results[k]["recall"] += rec
            results[k]["ndcg"] += ndcg

        user_count += 1

    if user_count > 0:
        for k in ks:
            results[k]["precision"] /= user_count
            results[k]["recall"] /= user_count
            results[k]["ndcg"] /= user_count
            results[k]["user_count"] = user_count

    return results


def evaluate_multiple(
    recommenders: dict[str, Recommender],
    user_train_interactions: dict[str, set[str]],
    user_test_interactions: dict[str, set[str]],
    all_item_ids: list[str],
    ks: list[int] | None = None,
) -> dict[str, dict]:
    return {
        name: evaluate_recommender(
            recommender,
            user_train_interactions,
            user_test_interactions,
            all_item_ids,
            ks=ks,
        )
        for name, recommender in recommenders.items()
    }
