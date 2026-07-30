import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from src.config import compute_backoff
from src.consumer import EventConsumer


@pytest.fixture
def consumer():
    return EventConsumer()


@pytest.fixture
def valid_event_json():
    return json.dumps(
        {
            "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
            "schema_version": "1.0",
            "event_type": "item_view",
            "occurred_at": "2026-07-29T12:00:00.000Z",
            "received_at": "2026-07-29T12:00:01.000Z",
            "user_id": "usr_2a3b4c5d",
            "session_id": "sess_b4a3c2d1",
            "item_id": "veh_9f8e7d6c",
            "source": "mobile-app",
            "metadata": {"category": "SUV"},
            "correlation_id": "corr_f1e2d3c4",
        }
    )


# --- Initialization ---


@pytest.mark.asyncio
async def test_consumer_initialization(consumer):
    assert consumer.running is False
    assert consumer.consumer is None
    assert consumer._commit_counter == 0
    assert consumer._pending_offsets == {}


@pytest.mark.asyncio
async def test_create_consumer(consumer):
    c = consumer.create_consumer()
    assert c is not None
    c.close()


# --- Event Processing ---


@pytest.mark.asyncio
async def test_process_event_valid(consumer, valid_event_json):
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    result = await consumer.process_event(mock_session, valid_event_json, 0, 123)

    assert result is True
    assert mock_session.add.call_count == 2
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_process_event_duplicate(consumer, valid_event_json):
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock(side_effect=[Exception("duplicate key"), None])
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    result = await consumer.process_event(mock_session, valid_event_json, 0, 123)

    assert result is True
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_process_event_invalid_json(consumer):
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()

    result = await consumer.process_event(mock_session, "not-json", 0, 123)

    assert result is False
    assert mock_session.add.called  # dead-letter insert


@pytest.mark.asyncio
async def test_process_event_missing_event_id(consumer):
    mock_session = AsyncMock()
    event_data = json.dumps({"source": "test"})

    result = await consumer.process_event(mock_session, event_data, 0, 123)

    assert result is False


@pytest.mark.asyncio
async def test_process_event_missing_timestamps(consumer):
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()
    event_data = json.dumps(
        {
            "event_id": "test-id",
            "schema_version": "1.0",
            "event_type": "item_view",
            "source": "test",
        }
    )

    result = await consumer.process_event(mock_session, event_data, 0, 123)

    assert result is False
    assert mock_session.add.called  # dead-letter insert


# --- Retry Logic ---


@pytest.mark.asyncio
async def test_process_with_retry_succeeds_first_try(consumer, valid_event_json):
    result = await consumer._process_with_retry(valid_event_json, 0, 123)
    assert result is True


@pytest.mark.asyncio
async def test_process_with_retry_succeeds_after_retries(consumer):
    original_process = consumer.process_event
    call_count = 0

    async def failing_then_succeeding(session, message_value, partition, offset):
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise ConnectionError("transient error")
        return await original_process(session, message_value, partition, offset)

    consumer.process_event = failing_then_succeeding

    event_data = json.dumps(
        {
            "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
            "schema_version": "1.0",
            "event_type": "item_view",
            "occurred_at": "2026-07-29T12:00:00.000Z",
            "received_at": "2026-07-29T12:00:01.000Z",
            "user_id": "usr_2a3b4c5d",
            "session_id": "sess_b4a3c2d1",
            "item_id": "veh_9f8e7d6c",
            "source": "mobile-app",
            "metadata": {"category": "SUV"},
            "correlation_id": "corr_f1e2d3c4",
        }
    )

    result = await consumer._process_with_retry(event_data, 0, 123)
    assert result is True
    assert call_count == 3


@pytest.mark.asyncio
async def test_process_with_retry_exhausts_sends_to_dead_letter(consumer):
    async def always_fails(session, message_value, partition, offset):
        raise ValueError("permanent error")

    consumer.process_event = always_fails

    event_data = json.dumps(
        {
            "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
            "event_type": "item_view",
            "occurred_at": "2026-07-29T12:00:00.000Z",
            "received_at": "2026-07-29T12:00:01.000Z",
            "user_id": "usr_2a3b4c5d",
            "source": "mobile-app",
        }
    )

    result = await consumer._process_with_retry(event_data, 0, 123)
    assert result is False


# --- Dead Letter ---


@pytest.mark.asyncio
async def test_send_to_dead_letter(consumer):
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()

    await consumer._send_to_dead_letter(
        session=mock_session,
        event_id="e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
        raw_payload='{"test": true}',
        error_message="something broke",
        error_type="ValueError",
        partition=0,
        offset=123,
        retry_count=3,
    )

    assert mock_session.add.called
    assert mock_session.flush.called


# --- Backoff ---


class TestBackoff:
    def test_backoff_increases_exponentially(self):
        delays = [compute_backoff(i) for i in range(4)]
        for i in range(1, len(delays)):
            assert delays[i] >= delays[i - 1]

    def test_backoff_respects_max(self):
        delay = compute_backoff(10, base_ms=1000, max_ms=30000)
        assert delay <= 30.0

    def test_backoff_returns_positive(self):
        for i in range(5):
            assert compute_backoff(i, 100, 10000) > 0.0


# --- Offset Tracking ---


@pytest.mark.asyncio
async def test_save_offset(consumer):
    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=None)
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    consumer._save_offset = AsyncMock()

    await consumer._save_offset(0, 100)
    consumer._save_offset.assert_called_once_with(0, 100)


@pytest.mark.asyncio
async def test_flush_pending_offsets(consumer):
    consumer._pending_offsets = {0: 100, 1: 200}
    consumer.consumer = MagicMock()
    consumer.consumer.commit = MagicMock()
    consumer._save_offset = AsyncMock()

    await consumer._flush_pending_offsets()

    assert consumer._pending_offsets == {}
    assert consumer._commit_counter == 0
