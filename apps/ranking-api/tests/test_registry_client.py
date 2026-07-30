from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.registry_client import RegistryClient


@pytest.fixture
def client():
    return RegistryClient("postgresql+asyncpg://u:p@localhost/db")


@pytest.mark.asyncio
async def test_get_active_version_prefers_is_active(client):
    mock_row = MagicMock()
    mock_row.fetchone.return_value = (
        2,
        "v2",
        "/path/to/v2.pkl",
        0.5,
        0.3,
        0.4,
        datetime(2026, 7, 29, 12, 0, 0, tzinfo=timezone.utc),
    )
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_row
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    result = await client.get_active_version("test_model")
    assert result is not None
    assert result["version_tag"] == "v2"

    sql = mock_session.execute.call_args[0][0].text
    assert "is_active DESC" in sql


@pytest.mark.asyncio
async def test_get_active_version_none(client):
    mock_row = MagicMock()
    mock_row.fetchone.return_value = None
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_row
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    result = await client.get_active_version("nonexistent")
    assert result is None


@pytest.mark.asyncio
async def test_list_versions_returns_all(client):
    mock_rows = [
        (
            2,
            "v2",
            "/path/v2.pkl",
            0.5,
            0.3,
            0.4,
            True,
            datetime(2026, 7, 29, 12, 0, 0, tzinfo=timezone.utc),
        ),
        (
            1,
            "v1",
            "/path/v1.pkl",
            0.4,
            0.2,
            0.3,
            False,
            datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc),
        ),
    ]
    mock_result = MagicMock()
    mock_result.fetchall.return_value = mock_rows
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    versions = await client.list_versions("test_model")
    assert len(versions) == 2
    assert versions[0]["version_tag"] == "v2"
    assert versions[0]["is_active"] is True
    assert versions[1]["version_tag"] == "v1"
    assert versions[1]["is_active"] is False


@pytest.mark.asyncio
async def test_list_versions_empty(client):
    mock_result = MagicMock()
    mock_result.fetchall.return_value = []
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    versions = await client.list_versions("nonexistent")
    assert versions == []


@pytest.mark.asyncio
async def test_activate_version_success(client):
    mock_row = MagicMock()
    mock_row.fetchone.return_value = (42,)
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_row
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    result = await client.activate_version("test_model", "v2")
    assert result is True

    assert mock_session.execute.call_count == 3
    mock_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_activate_version_not_found(client):
    mock_row = MagicMock()
    mock_row.fetchone.return_value = None
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_row
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    result = await client.activate_version("test_model", "nonexistent")
    assert result is False
    mock_session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_list_models(client):
    mock_rows = [
        ("logistic_regression", "LogisticRegression", 3),
        ("popularity", "PopularityBaseline", 1),
    ]
    mock_result = MagicMock()
    mock_result.fetchall.return_value = mock_rows
    mock_session = AsyncMock()
    mock_session.execute.return_value = mock_result
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None
    client._session_factory = MagicMock(return_value=mock_cm)

    models = await client.list_models()
    assert len(models) == 2
    assert models[0]["model_name"] == "logistic_regression"
    assert models[0]["version_count"] == 3


@pytest.mark.asyncio
async def test_close_disposes_engine(client):
    client._engine = AsyncMock()
    await client.close()
    client._engine.dispose.assert_called_once()
