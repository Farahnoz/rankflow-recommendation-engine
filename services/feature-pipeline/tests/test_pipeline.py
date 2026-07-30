from unittest.mock import AsyncMock

import pytest

from src.pipeline import EVENT_WEIGHT_MAP, TRACKED_EVENTS


class TestPipelineConstants:
    def test_event_weight_map_contains_expected_keys(self):
        assert "item_view" in EVENT_WEIGHT_MAP
        assert "favorite" in EVENT_WEIGHT_MAP
        assert "purchase" in EVENT_WEIGHT_MAP
        assert "seller_contact" in EVENT_WEIGHT_MAP

    def test_tracked_events_matches_weight_map(self):
        assert TRACKED_EVENTS == frozenset(EVENT_WEIGHT_MAP.keys())

    def test_weight_values(self):
        assert EVENT_WEIGHT_MAP["item_view"] == "view_count"
        assert EVENT_WEIGHT_MAP["favorite"] == "favorite_count"
        assert EVENT_WEIGHT_MAP["purchase"] == "purchase_count"
        assert EVENT_WEIGHT_MAP["seller_contact"] == "contact_count"


class TestAggregateItemEvents:
    @pytest.mark.asyncio
    async def test_empty_result_returns_empty_list(self):
        mock_session = AsyncMock()

        class MockResult:
            def fetchall(self):
                return []

        async def async_execute(*args, **kwargs):
            return MockResult()

        mock_session.execute = AsyncMock(side_effect=async_execute)

        from src.pipeline import aggregate_item_events

        result = await aggregate_item_events(mock_session, window_days=30)
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_item_dicts(self):
        from datetime import datetime, timezone

        mock_session = AsyncMock()

        class MockResult:
            def fetchall(self):
                return [
                    ("veh_1", 10, 2, 1, 0, datetime.now(timezone.utc)),
                    ("veh_2", 5, 0, 0, 1, datetime.now(timezone.utc)),
                ]

        async def async_execute(*args, **kwargs):
            return MockResult()

        mock_session.execute = AsyncMock(side_effect=async_execute)

        from src.pipeline import aggregate_item_events

        result = await aggregate_item_events(mock_session, window_days=30)
        assert len(result) == 2
        assert result[0]["item_id"] == "veh_1"
        assert result[0]["view_count"] == 10.0
        assert result[0]["purchase_count"] == 1.0
        assert result[1]["item_id"] == "veh_2"
        assert result[1]["contact_count"] == 1.0
