from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_fetch_dead_letters_empty():
    from scripts.reprocess_dead_letter import fetch_dead_letters

    mock_result = MagicMock()
    mock_result.fetchall.return_value = []
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    result = await fetch_dead_letters(mock_session, limit=10)
    assert result == []


@pytest.mark.asyncio
async def test_fetch_dead_letters_returns_rows():
    from scripts.reprocess_dead_letter import fetch_dead_letters

    mock_row = (
        1,
        "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
        "rankflow.events.v1",
        0,
        42,
        "test error",
        "ValueError",
        {"event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f", "event_type": "item_view"},
        3,
        datetime(2026, 7, 29, 12, 0, 0, tzinfo=timezone.utc),
    )
    mock_result = MagicMock()
    mock_result.fetchall.return_value = [mock_row]
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result

    result = await fetch_dead_letters(mock_session, limit=100)
    assert len(result) == 1
    assert result[0]["id"] == 1
    assert result[0]["event_id"] == "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f"
    assert result[0]["retry_count"] == 3
    assert result[0]["error_type"] == "ValueError"


@pytest.mark.asyncio
async def test_delete_dead_letter():
    from scripts.reprocess_dead_letter import delete_dead_letter

    mock_session = AsyncMock()

    await delete_dead_letter(mock_session, 42)
    assert mock_session.execute.called
    assert mock_session.commit.called


def test_publish_to_kafka_success():
    from scripts.reprocess_dead_letter import publish_to_kafka

    mock_producer = MagicMock()
    result = publish_to_kafka(
        mock_producer,
        {"event_id": "test"},
        "test-event-id",
    )
    assert result is True
    mock_producer.produce.assert_called_once()
    mock_producer.flush.assert_called_once_with(timeout=5)


def test_publish_to_kafka_failure():
    from scripts.reprocess_dead_letter import publish_to_kafka

    mock_producer = MagicMock()
    mock_producer.produce.side_effect = RuntimeError("Kafka down")

    result = publish_to_kafka(
        mock_producer,
        {"event_id": "test"},
        "test-event-id",
    )
    assert result is False
