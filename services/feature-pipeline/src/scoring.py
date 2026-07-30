"""
Popularity scoring functions for RankFlow.

Scoring formula:
  base_score = w_view * views + w_fav * favorites + w_purchase * purchases + w_contact * contacts
  decayed_score = base_score * exp(-lambda * days_since_last_event)
"""

from datetime import datetime, timezone
from typing import Any, Optional

from src.config import settings


def compute_base_score(
    view_count: float = 0,
    favorite_count: float = 0,
    purchase_count: float = 0,
    contact_count: float = 0,
) -> float:
    return (
        settings.weight_view * view_count
        + settings.weight_favorite * favorite_count
        + settings.weight_purchase * purchase_count
        + settings.weight_contact * contact_count
    )


def compute_decayed_score(
    base_score: float,
    days_since_last_event: float,
) -> float:
    import math

    decay = math.exp(-settings.decay_lambda * max(days_since_last_event, 0.0))
    return base_score * decay


def score_item(
    view_count: float,
    favorite_count: float,
    purchase_count: float,
    contact_count: float,
    last_event_at: Optional[datetime],
    reference_time: Optional[datetime] = None,
) -> float:
    base = compute_base_score(view_count, favorite_count, purchase_count, contact_count)

    if last_event_at is None or base <= 0:
        return 0.0

    ref = reference_time or datetime.now(timezone.utc)
    days_since = (ref - last_event_at).total_seconds() / 86400.0
    return compute_decayed_score(base, days_since)


def score_items_batch(
    items: list[dict[str, Any]],
    reference_time: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    ref = reference_time or datetime.now(timezone.utc)

    scored: list[dict[str, Any]] = []
    for item in items:
        score = score_item(
            view_count=item.get("view_count", 0),
            favorite_count=item.get("favorite_count", 0),
            purchase_count=item.get("purchase_count", 0),
            contact_count=item.get("contact_count", 0),
            last_event_at=item.get("updated_at"),
            reference_time=ref,
        )
        if score > 0:
            scored.append(
                {
                    "item_id": item.get("item_id"),
                    "score": round(score, 4),
                    "view_count": item.get("view_count", 0),
                    "favorite_count": item.get("favorite_count", 0),
                    "purchase_count": item.get("purchase_count", 0),
                    "contact_count": item.get("contact_count", 0),
                }
            )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored
