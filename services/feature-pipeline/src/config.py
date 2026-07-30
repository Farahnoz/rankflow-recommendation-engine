import math
from dataclasses import dataclass
from typing import Optional


@dataclass
class Settings:
    postgres_connection_string: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/rankflow"
    )
    redis_connection_string: str = "localhost:6379"
    redis_cache_ttl_seconds: int = 3600

    # Popularity weights
    weight_view: float = 1.0
    weight_favorite: float = 3.0
    weight_purchase: float = 10.0
    weight_contact: float = 5.0

    # Time decay
    decay_lambda: float = 0.05
    window_days: int = 30

    # Batch config
    popular_item_limit: int = 100
    min_events_for_popularity: int = 1


settings = Settings()


def time_decay_weight(
    days_since_event: float,
    decay_lambda: Optional[float] = None,
) -> float:
    lam = decay_lambda if decay_lambda is not None else settings.decay_lambda
    return math.exp(-lam * max(days_since_event, 0.0))
