from unittest.mock import AsyncMock, MagicMock

import pytest

from src.popularity import (
    PopularityService,
    CACHE_TTL,
    FEATURE_CACHE_TTL,
    FEATURE_CACHE_PREFIX,
)


@pytest.mark.asyncio
async def test_load_from_cache_hit():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.get.return_value = '[{"item_id": "veh_1", "score": 0.5}]'
    service._redis = mock_redis

    result = await service._load_from_cache()
    assert result is not None
    assert result[0]["item_id"] == "veh_1"
    mock_redis.get.assert_called_once_with("popular:items")


@pytest.mark.asyncio
async def test_load_from_cache_miss():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.get.return_value = None
    service._redis = mock_redis

    result = await service._load_from_cache()
    assert result is None


@pytest.mark.asyncio
async def test_load_from_cache_redis_unavailable():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    service._redis = None

    result = await service._load_from_cache()
    assert result is None


@pytest.mark.asyncio
async def test_save_to_cache():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    service._redis = mock_redis

    items = [{"item_id": "veh_1", "score": 0.5}]
    await service._save_to_cache(items)
    mock_redis.setex.assert_called_once()
    args, _ = mock_redis.setex.call_args
    assert args[0] == "popular:items"
    assert args[1] == CACHE_TTL


@pytest.mark.asyncio
async def test_save_to_cache_redis_unavailable():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    service._redis = None

    await service._save_to_cache([{"item_id": "veh_1", "score": 0.5}])
    # Should not raise


@pytest.mark.asyncio
async def test_get_popular_items_with_cache_hit():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.get.return_value = (
        '[{"item_id": "veh_1", "score": 0.5}, {"item_id": "veh_2", "score": 0.3}]'
    )
    service._redis = mock_redis

    result = await service.get_popular_items(limit=2)
    assert len(result) == 2
    assert result[0]["item_id"] == "veh_1"


@pytest.mark.asyncio
async def test_get_popular_items_bypass_cache():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    service._redis = AsyncMock()
    service._load_from_database = AsyncMock(return_value=[])

    result = await service.get_popular_items(limit=5, skip_cache=True)
    assert result == []


@pytest.mark.asyncio
async def test_load_item_feature_from_cache_hit():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.hgetall.return_value = {
        "view_count": "10",
        "favorite_count": "2",
        "purchase_count": "1",
        "contact_count": "0",
        "popularity_score": "15.5",
    }
    service._redis = mock_redis

    result = await service._load_item_feature_from_cache("veh_1")
    assert result is not None
    assert result["item_id"] == "veh_1"
    assert result["view_count"] == 10.0
    assert result["score"] == 15.5
    mock_redis.hgetall.assert_called_once_with(f"{FEATURE_CACHE_PREFIX}veh_1")


@pytest.mark.asyncio
async def test_load_item_feature_from_cache_miss():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.hgetall.return_value = {}
    service._redis = mock_redis

    result = await service._load_item_feature_from_cache("veh_1")
    assert result is None


@pytest.mark.asyncio
async def test_load_item_feature_from_cache_no_redis():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    service._redis = None

    result = await service._load_item_feature_from_cache("veh_1")
    assert result is None


@pytest.mark.asyncio
async def test_save_item_feature_to_cache():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    service._redis = mock_redis

    features = {"view_count": 10, "favorite_count": 2}
    await service._save_item_feature_to_cache("veh_1", features)
    mock_redis.hset.assert_called_once_with(
        f"{FEATURE_CACHE_PREFIX}veh_1", mapping=features
    )
    mock_redis.expire.assert_called_once_with(
        f"{FEATURE_CACHE_PREFIX}veh_1", FEATURE_CACHE_TTL
    )


@pytest.mark.asyncio
async def test_get_item_features_from_cache():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.hgetall.return_value = {
        "view_count": "5",
        "favorite_count": "1",
        "purchase_count": "0",
        "contact_count": "0",
        "popularity_score": "8.0",
    }
    service._redis = mock_redis

    result = await service.get_item_features("veh_1")
    assert result is not None
    assert result["item_id"] == "veh_1"
    assert result["view_count"] == 5.0


@pytest.mark.asyncio
async def test_get_item_features_db_fallback():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.hgetall.return_value = {}
    service._redis = mock_redis

    mock_result = MagicMock()
    mock_result.fetchone.return_value = ("veh_db", 3, 0, 1, 2, 12.5)
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    service._session_factory = MagicMock(return_value=mock_cm)

    result = await service.get_item_features("veh_db")
    assert result is not None
    assert result["item_id"] == "veh_db"
    assert result["view_count"] == 3.0
    assert result["score"] == 12.5


@pytest.mark.asyncio
async def test_get_item_features_not_found():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()
    mock_redis.hgetall.return_value = {}
    service._redis = mock_redis

    mock_result = MagicMock()
    mock_result.fetchone.return_value = None
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    service._session_factory = MagicMock(return_value=mock_cm)

    result = await service.get_item_features("nonexistent")
    assert result is None


@pytest.mark.asyncio
async def test_get_item_features_batch():
    service = PopularityService(
        db_connection_string="postgresql+asyncpg://u:p@localhost/db",
        redis_connection_string="localhost:6379",
    )
    mock_redis = AsyncMock()

    async def hgetall_side_effect(key):
        if "cached" in key:
            return {
                "view_count": "10",
                "favorite_count": "2",
                "purchase_count": "0",
                "contact_count": "1",
                "popularity_score": "20.0",
            }
        return {}

    mock_redis.hgetall = AsyncMock(side_effect=hgetall_side_effect)
    service._redis = mock_redis

    mock_row_cached = ("veh_cached", 10, 2, 0, 1, 20.0)
    mock_row_db = ("veh_db", 5, 0, 0, 0, 5.0)
    mock_result = MagicMock()
    mock_result.fetchall.return_value = [mock_row_cached, mock_row_db]
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    service._session_factory = MagicMock(return_value=mock_cm)

    result = await service.get_item_features_batch(["veh_cached", "veh_db"])
    assert "veh_cached" in result
    assert "veh_db" in result
