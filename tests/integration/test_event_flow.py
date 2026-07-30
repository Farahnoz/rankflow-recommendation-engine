"""
Integration tests for the full event flow:
  HTTP POST → Ingestion API → Redpanda → Consumer → PostgreSQL

These tests require the full Docker Compose stack to be running.
Run with: docker compose up -d && pytest tests/integration/ -v
"""

import uuid
import pytest
import requests
import asyncpg
from datetime import datetime, timezone

INGESTION_URL = "http://localhost:5000/api/v1/events"
POSTGRES_DSN = "postgresql://postgres:postgres@localhost:5432/rankflow"
KAFKA_BROKER = "localhost:9092"


def _make_event(event_type="item_view", **overrides):
    event_id = overrides.pop("event_id", str(uuid.uuid4()))
    return {
        "event_id": event_id,
        "schema_version": "1.0",
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "received_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "user_id": "usr_integration_test",
        "session_id": "sess_integration_test",
        "item_id": "veh_integration_test",
        "source": "integration-test",
        "metadata": {"test": True},
        "correlation_id": str(uuid.uuid4()),
        **overrides,
    }


class TestEventFlowIntegration:
    """
    Prerequisites: docker compose up -d (PostgreSQL, Redpanda, Ingestion API)
    Skip these tests if infrastructure is not available.
    """

    @pytest.fixture(autouse=True)
    def check_infra(self):
        try:
            r = requests.get(
                f"{INGESTION_URL.replace('/api/v1/events', '/health')}", timeout=2
            )
            assert r.status_code == 200
        except (requests.ConnectionError, AssertionError):
            pytest.skip(
                "Infrastructure not available. Start with: docker compose up -d"
            )

    def test_ingestion_api_health(self):
        r = requests.get(
            f"{INGESTION_URL.replace('/api/v1/events', '/health')}", timeout=2
        )
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "healthy"
        assert data["service"] == "ingestion-api"

    def test_submit_valid_event_returns_202(self):
        event = _make_event()
        r = requests.post(INGESTION_URL, json=event, timeout=5)
        assert r.status_code == 202, f"Expected 202, got {r.status_code}: {r.text}"
        data = r.json()
        assert data["accepted"] is True
        assert data["duplicate"] is False
        assert data["eventId"] == event["event_id"]

    def test_duplicate_event_returns_409(self):
        event = _make_event()
        r1 = requests.post(INGESTION_URL, json=event, timeout=5)
        assert r1.status_code == 202

        r2 = requests.post(INGESTION_URL, json=event, timeout=5)
        assert r2.status_code == 409, f"Expected 409, got {r2.status_code}: {r2.text}"
        data = r2.json()
        assert data["duplicate"] is True

    def test_invalid_event_returns_400(self):
        event = _make_event(event_type="invalid_type")
        r = requests.post(INGESTION_URL, json=event, timeout=5)
        assert r.status_code == 400
        data = r.json()
        assert "VALIDATION_ERROR" in data["code"]

    def test_missing_required_fields_returns_400(self):
        r = requests.post(INGESTION_URL, json={}, timeout=5)
        assert r.status_code == 400

    @pytest.mark.asyncio
    async def test_event_persisted_in_postgresql(self):
        event = _make_event()
        r = requests.post(INGESTION_URL, json=event, timeout=5)
        assert r.status_code == 202

        conn = await asyncpg.connect(POSTGRES_DSN)
        try:
            row = await conn.fetchrow(
                "SELECT event_id, event_type, source FROM raw_events WHERE event_id = $1",
                event["event_id"],
            )
            assert row is not None, f"Event {event['event_id']} not found in PostgreSQL"
            assert row["event_type"] == "item_view"
            assert row["source"] == "integration-test"
        finally:
            await conn.close()

    def test_multiple_events_accepted(self):
        ids = []
        for i in range(5):
            event = _make_event(item_id=f"veh_test_{i}")
            r = requests.post(INGESTION_URL, json=event, timeout=5)
            assert r.status_code == 202
            ids.append(event["event_id"])
        assert len(ids) == 5
