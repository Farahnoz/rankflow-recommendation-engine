from unittest.mock import AsyncMock

import pytest

from src.pipeline import (
    write_item_features_to_redis,
    FEATURE_CACHE_PREFIX,
    FEATURE_CACHE_TTL,
)


class TestWriteItemFeaturesToRedis:
    @pytest.mark.asyncio
    async def test_writes_all_items_to_redis(self):
        mock_redis = AsyncMock()
        scored_items = [
            {
                "item_id": "veh_1",
                "view_count": 10.0,
                "favorite_count": 2.0,
                "purchase_count": 1.0,
                "contact_count": 0.0,
                "score": 25.0,
            },
            {
                "item_id": "veh_2",
                "view_count": 5.0,
                "favorite_count": 0.0,
                "purchase_count": 0.0,
                "contact_count": 1.0,
                "score": 10.0,
            },
        ]

        await write_item_features_to_redis(mock_redis, scored_items)

        assert mock_redis.hset.call_count == 2
        assert mock_redis.expire.call_count == 2

        mock_redis.hset.assert_any_call(
            f"{FEATURE_CACHE_PREFIX}veh_1",
            mapping={
                "view_count": "10.0",
                "favorite_count": "2.0",
                "purchase_count": "1.0",
                "contact_count": "0.0",
                "popularity_score": "25.0",
            },
        )
        mock_redis.hset.assert_any_call(
            f"{FEATURE_CACHE_PREFIX}veh_2",
            mapping={
                "view_count": "5.0",
                "favorite_count": "0.0",
                "purchase_count": "0.0",
                "contact_count": "1.0",
                "popularity_score": "10.0",
            },
        )

    @pytest.mark.asyncio
    async def test_sets_expiry_on_each_key(self):
        mock_redis = AsyncMock()
        scored_items = [
            {
                "item_id": "veh_1",
                "view_count": 1.0,
                "favorite_count": 0.0,
                "purchase_count": 0.0,
                "contact_count": 0.0,
                "score": 1.0,
            },
        ]

        await write_item_features_to_redis(mock_redis, scored_items)
        mock_redis.expire.assert_called_once_with(
            f"{FEATURE_CACHE_PREFIX}veh_1", FEATURE_CACHE_TTL
        )

    @pytest.mark.asyncio
    async def test_empty_items_does_not_call_redis(self):
        mock_redis = AsyncMock()
        await write_item_features_to_redis(mock_redis, [])
        mock_redis.hset.assert_not_called()
        mock_redis.expire.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_redis_error_gracefully(self):
        mock_redis = AsyncMock()
        mock_redis.hset.side_effect = Exception("Connection refused")

        scored_items = [
            {
                "item_id": "veh_1",
                "view_count": 1.0,
                "favorite_count": 0.0,
                "purchase_count": 0.0,
                "contact_count": 0.0,
                "score": 1.0,
            },
        ]

        await write_item_features_to_redis(mock_redis, scored_items)
        # Should not raise
