"""
Batch feature pipeline for RankFlow.

Computes item feature aggregates from raw_events and writes
popularity scores to the item_features table and Redis hashes
for low-latency online serving.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

import redis.asyncio as aioredis
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.config import settings
from src.scoring import score_items_batch

logger = structlog.get_logger()

EVENT_WEIGHT_MAP = {
    "item_view": "view_count",
    "favorite": "favorite_count",
    "purchase": "purchase_count",
    "seller_contact": "contact_count",
}

TRACKED_EVENTS = frozenset(EVENT_WEIGHT_MAP.keys())

FEATURE_CACHE_PREFIX = "feature:item:"
FEATURE_CACHE_TTL = 3600


def _build_engine():
    return create_async_engine(
        settings.postgres_connection_string,
        echo=False,
        pool_size=2,
        max_overflow=5,
        connect_args={
            "server_settings": {"statement_timeout": "10000"},
        },
    )


def _session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def _create_redis() -> Optional[aioredis.Redis]:
    try:
        return aioredis.from_url(
            f"redis://{settings.redis_connection_string}",
            decode_responses=True,
        )
    except Exception as e:
        logger.warning("redis_unavailable_for_features", error=str(e))
        return None


async def aggregate_item_events(
    session: AsyncSession,
    window_days: int,
) -> list[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    query = text(
        """
        SELECT
            item_id,
            COUNT(*) FILTER (WHERE event_type = 'item_view') AS view_count,
            COUNT(*) FILTER (WHERE event_type = 'favorite') AS favorite_count,
            COUNT(*) FILTER (WHERE event_type = 'purchase') AS purchase_count,
            COUNT(*) FILTER (WHERE event_type = 'seller_contact') AS contact_count,
            MAX(occurred_at) AS last_event_at
        FROM raw_events
        WHERE item_id IS NOT NULL
          AND event_type = ANY(:event_types)
          AND occurred_at >= :cutoff
          AND ingested_at >= :cutoff
        GROUP BY item_id
        """,
    )
    result = await session.execute(
        query,
        {
            "event_types": list(TRACKED_EVENTS),
            "cutoff": cutoff,
        },
    )
    rows = result.fetchall()
    return [
        {
            "item_id": row[0],
            "view_count": float(row[1] or 0),
            "favorite_count": float(row[2] or 0),
            "purchase_count": float(row[3] or 0),
            "contact_count": float(row[4] or 0),
            "updated_at": row[5],
        }
        for row in rows
        if row[0] is not None
    ]


async def upsert_item_features(
    session: AsyncSession,
    scored_items: list[dict],
):
    now = datetime.now(timezone.utc)
    for item in scored_items:
        await session.execute(
            text(
                """
                INSERT INTO item_features
                    (item_id, view_count, favorite_count, purchase_count,
                     contact_count, popularity_score, updated_at)
                VALUES
                    (:item_id, :view_count, :favorite_count, :purchase_count,
                     :contact_count, :popularity_score, :updated_at)
                ON CONFLICT (item_id) DO UPDATE SET
                    view_count = EXCLUDED.view_count,
                    favorite_count = EXCLUDED.favorite_count,
                    purchase_count = EXCLUDED.purchase_count,
                    contact_count = EXCLUDED.contact_count,
                    popularity_score = EXCLUDED.popularity_score,
                    updated_at = EXCLUDED.updated_at
                """,
            ),
            {
                "item_id": item["item_id"],
                "view_count": item["view_count"],
                "favorite_count": item["favorite_count"],
                "purchase_count": item["purchase_count"],
                "contact_count": item["contact_count"],
                "popularity_score": item["score"],
                "updated_at": now,
            },
        )
    await session.commit()


async def write_item_features_to_redis(
    redis_client: aioredis.Redis,
    scored_items: list[dict],
):
    for item in scored_items:
        try:
            key = f"{FEATURE_CACHE_PREFIX}{item['item_id']}"
            mapping = {
                "view_count": str(item["view_count"]),
                "favorite_count": str(item["favorite_count"]),
                "purchase_count": str(item["purchase_count"]),
                "contact_count": str(item["contact_count"]),
                "popularity_score": str(item["score"]),
            }
            await redis_client.hset(key, mapping=mapping)
            await redis_client.expire(key, FEATURE_CACHE_TTL)
        except Exception as e:
            logger.warning(
                "redis_feature_write_failed",
                item_id=item["item_id"],
                error=str(e),
            )


async def run_feature_pipeline(window_days: Optional[int] = None):
    wd = window_days or settings.window_days
    logger.info("feature_pipeline_started", window_days=wd)

    engine = _build_engine()
    sf = _session_factory(engine)
    redis_client = _create_redis()

    try:
        async with sf() as session:
            raw_items = await aggregate_item_events(session, wd)
            logger.info(
                "aggregation_complete",
                raw_item_count=len(raw_items),
            )

            if not raw_items:
                logger.info("no_items_to_score")
                return []

            scored = score_items_batch(raw_items)
            logger.info(
                "scoring_complete",
                scored_count=len(scored),
            )

            await upsert_item_features(session, scored)
            logger.info(
                "db_upsert_complete",
                items_updated=len(scored),
            )

            if redis_client is not None:
                await write_item_features_to_redis(redis_client, scored)
                logger.info(
                    "redis_features_updated",
                    items_written=len(scored),
                )

            return scored

    finally:
        if redis_client is not None:
            await redis_client.aclose()
        await engine.dispose()


async def main():
    import structlog

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    scored = await run_feature_pipeline()
    logger.info("pipeline_exit", total_scored=len(scored))


if __name__ == "__main__":
    asyncio.run(main())
