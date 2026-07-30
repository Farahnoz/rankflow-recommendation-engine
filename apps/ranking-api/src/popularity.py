"""
Popularity-based recommendation service.

Reads item features from PostgreSQL, scores with time decay,
caches results in Redis. Exposes Prometheus metrics for cache
hit rate and online feature lookup with Redis hash fallback.
"""

import json
from typing import Any, Optional

import redis.asyncio as aioredis
import structlog
from prometheus_client import Counter
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from src.resilience import (
    call_with_circuit_breaker,
    postgres_circuit_breaker,
    redis_circuit_breaker,
)

logger = structlog.get_logger()

WEIGHT_VIEW = 1.0
WEIGHT_FAVORITE = 3.0
WEIGHT_PURCHASE = 10.0
WEIGHT_CONTACT = 5.0
DECAY_LAMBDA = 0.05
CACHE_TTL = 300
POPULAR_CACHE_KEY = "popular:items"
FEATURE_CACHE_TTL = 3600
FEATURE_CACHE_PREFIX = "feature:item:"
DEFAULT_LIMIT = 10
MAX_LIMIT = 100

cache_hits = Counter(
    "rankflow_cache_hits_total",
    "Total cache hits",
    labelnames=["service", "cache"],
)
cache_misses = Counter(
    "rankflow_cache_misses_total",
    "Total cache misses",
    labelnames=["service", "cache"],
)
cache_requests = Counter(
    "rankflow_cache_requests_total",
    "Total cache requests",
    labelnames=["service", "cache"],
)


class PopularityService:
    def __init__(
        self,
        db_connection_string: str,
        redis_connection_string: str,
    ):
        connect_args = {
            "server_settings": {"statement_timeout": "5000"},
        }
        self._engine = create_async_engine(
            db_connection_string,
            echo=False,
            pool_size=2,
            max_overflow=5,
            connect_args=connect_args,
        )
        self._session_factory = async_sessionmaker(
            self._engine, class_=AsyncSession, expire_on_commit=False
        )
        self._redis: Optional[aioredis.Redis] = None
        self._redis_available = False
        try:
            self._redis = aioredis.from_url(
                f"redis://{redis_connection_string}",
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
        except Exception as e:
            logger.warning("redis_unavailable", error=str(e))

    async def close(self):
        if self._redis:
            await self._redis.aclose()
        await self._engine.dispose()

    async def _load_from_cache(self) -> Optional[list[dict[str, Any]]]:
        cache_requests.labels(service="ranking-api", cache="popular").inc()
        if not self._redis:
            cache_misses.labels(service="ranking-api", cache="popular").inc()
            return None

        async def _get():
            return await self._redis.get(POPULAR_CACHE_KEY)

        async def _cache_miss():
            return None

        try:
            data = await call_with_circuit_breaker(
                redis_circuit_breaker,
                _get,
                fallback_name="cache_miss",
                fallback_fn=_cache_miss,
            )
            if data:
                cache_hits.labels(service="ranking-api", cache="popular").inc()
                return json.loads(data)
        except Exception as e:
            logger.warning("cache_read_failed", error=str(e))
        cache_misses.labels(service="ranking-api", cache="popular").inc()
        return None

    async def _save_to_cache(self, items: list[dict[str, Any]]):
        if not self._redis:
            return

        async def _setex():
            await self._redis.setex(POPULAR_CACHE_KEY, CACHE_TTL, json.dumps(items))

        async def _noop():
            pass

        try:
            await call_with_circuit_breaker(
                redis_circuit_breaker,
                _setex,
                fallback_name="skip_cache_write",
                fallback_fn=_noop,
            )
        except Exception as e:
            logger.warning("cache_write_failed", error=str(e))

    async def _load_from_database(self, limit: int) -> list[dict[str, Any]]:
        async def _query():
            async with self._session_factory() as session:
                result = await session.execute(
                    text(
                        """
                        SELECT item_id, view_count, favorite_count,
                               purchase_count, contact_count,
                               popularity_score, updated_at
                        FROM item_features
                        WHERE popularity_score > 0
                        ORDER BY popularity_score DESC
                        LIMIT :limit
                        """,
                    ),
                    {"limit": limit},
                )
                rows = result.fetchall()
                return [
                    {
                        "item_id": row[0],
                        "score": round(float(row[5] or 0), 4),
                        "view_count": float(row[1] or 0),
                        "favorite_count": float(row[2] or 0),
                        "purchase_count": float(row[3] or 0),
                        "contact_count": float(row[4] or 0),
                    }
                    for row in rows
                ]

        async def _empty():
            return []

        return await call_with_circuit_breaker(
            postgres_circuit_breaker,
            _query,
            fallback_name="empty_result",
            fallback_fn=_empty,
        )

    async def get_popular_items(
        self,
        limit: int = DEFAULT_LIMIT,
        skip_cache: bool = False,
    ) -> list[dict[str, Any]]:
        effective_limit = min(max(limit, 1), MAX_LIMIT)

        if not skip_cache:
            cached = await self._load_from_cache()
            if cached is not None:
                logger.info("popular_cache_hit", count=len(cached))
                return cached[:effective_limit]

        logger.info("popular_cache_miss_loading_db")
        items = await self._load_from_database(effective_limit)

        if items:
            await self._save_to_cache(items)
            logger.info("popular_cache_updated", count=len(items))

        return items

    async def _load_item_feature_from_cache(
        self, item_id: str
    ) -> Optional[dict[str, Any]]:
        cache_requests.labels(service="ranking-api", cache="item_features").inc()
        if not self._redis:
            cache_misses.labels(service="ranking-api", cache="item_features").inc()
            return None

        async def _hgetall():
            key = f"{FEATURE_CACHE_PREFIX}{item_id}"
            data = await self._redis.hgetall(key)
            if data:
                return {
                    "item_id": item_id,
                    "view_count": float(data.get("view_count", 0)),
                    "favorite_count": float(data.get("favorite_count", 0)),
                    "purchase_count": float(data.get("purchase_count", 0)),
                    "contact_count": float(data.get("contact_count", 0)),
                    "score": float(data.get("popularity_score", 0)),
                }
            return None

        async def _miss():
            return None

        try:
            result = await call_with_circuit_breaker(
                redis_circuit_breaker,
                _hgetall,
                fallback_name="cache_miss",
                fallback_fn=_miss,
            )
            if result is not None:
                cache_hits.labels(service="ranking-api", cache="item_features").inc()
                return result
        except Exception as e:
            logger.warning(
                "item_feature_cache_read_failed", item_id=item_id, error=str(e)
            )
        cache_misses.labels(service="ranking-api", cache="item_features").inc()
        return None

    async def _load_item_feature_from_db(
        self, item_id: str
    ) -> Optional[dict[str, Any]]:
        async def _query():
            async with self._session_factory() as session:
                result = await session.execute(
                    text(
                        """
                        SELECT item_id, view_count, favorite_count,
                               purchase_count, contact_count,
                               popularity_score
                        FROM item_features
                        WHERE item_id = :item_id
                        """,
                    ),
                    {"item_id": item_id},
                )
                row = result.fetchone()
                if row is None:
                    return None
                return {
                    "item_id": row[0],
                    "view_count": float(row[1] or 0),
                    "favorite_count": float(row[2] or 0),
                    "purchase_count": float(row[3] or 0),
                    "contact_count": float(row[4] or 0),
                    "score": round(float(row[5] or 0), 4),
                }

        async def _not_found():
            return None

        return await call_with_circuit_breaker(
            postgres_circuit_breaker,
            _query,
            fallback_name="not_found",
            fallback_fn=_not_found,
        )

    async def _save_item_feature_to_cache(self, item_id: str, features: dict[str, Any]):
        if not self._redis:
            return

        async def _hset():
            key = f"{FEATURE_CACHE_PREFIX}{item_id}"
            await self._redis.hset(key, mapping=features)
            await self._redis.expire(key, FEATURE_CACHE_TTL)

        async def _noop():
            pass

        try:
            await call_with_circuit_breaker(
                redis_circuit_breaker,
                _hset,
                fallback_name="skip_feature_cache_write",
                fallback_fn=_noop,
            )
        except Exception as e:
            logger.warning(
                "item_feature_cache_write_failed",
                item_id=item_id,
                error=str(e),
            )

    async def get_item_features(self, item_id: str) -> Optional[dict[str, Any]]:
        cached = await self._load_item_feature_from_cache(item_id)
        if cached is not None:
            return cached

        features = await self._load_item_feature_from_db(item_id)
        if features is not None:
            await self._save_item_feature_to_cache(
                item_id,
                {k: v for k, v in features.items() if k != "item_id"},
            )
        return features

    async def get_item_features_batch(
        self, item_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        uncached: list[str] = []

        for item_id in item_ids:
            cached = await self._load_item_feature_from_cache(item_id)
            if cached is not None:
                result[item_id] = cached
            else:
                uncached.append(item_id)

        if uncached:

            async def _batch_query():
                async with self._session_factory() as session:
                    rows = await session.execute(
                        text(
                            """
                            SELECT item_id, view_count, favorite_count,
                                   purchase_count, contact_count,
                                   popularity_score
                            FROM item_features
                            WHERE item_id = ANY(:item_ids)
                            """,
                        ),
                        {"item_ids": uncached},
                    )
                    batch: dict[str, dict[str, Any]] = {}
                    for row in rows.fetchall():
                        features = {
                            "item_id": row[0],
                            "view_count": float(row[1] or 0),
                            "favorite_count": float(row[2] or 0),
                            "purchase_count": float(row[3] or 0),
                            "contact_count": float(row[4] or 0),
                            "score": round(float(row[5] or 0), 4),
                        }
                        batch[row[0]] = features
                    return batch

            async def _empty():
                return {}

            try:
                batch_result = await call_with_circuit_breaker(
                    postgres_circuit_breaker,
                    _batch_query,
                    fallback_name="empty_batch",
                    fallback_fn=_empty,
                )
                for item_id, features in batch_result.items():
                    result[item_id] = features
                    await self._save_item_feature_to_cache(
                        item_id,
                        {k: v for k, v in features.items() if k != "item_id"},
                    )
            except Exception as e:
                logger.warning("batch_query_failed", error=str(e))

        return result
