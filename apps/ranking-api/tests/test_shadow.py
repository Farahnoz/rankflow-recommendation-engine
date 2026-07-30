from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.shadow import ShadowComparison, ShadowEvaluator


class FakeRecommender:
    def __init__(self, items: list[str] | None = None):
        self._items = items or ["a", "b", "c", "d", "e"]

    def recommend(
        self, candidates: list[str], k: int = 10, user_id: str | None = None
    ) -> list[str]:
        return self._items[:k]


@pytest.mark.asyncio
async def test_configure_sets_defaults():
    ev = ShadowEvaluator()
    assert ev._primary_model_name == "popularity"
    assert ev._shadow_configs == []
    assert ev._traffic_fraction == 1.0

    ev.configure(
        primary_model_name="test_primary",
        shadow_models=[{"model": FakeRecommender(), "name": "test_shadow"}],
        traffic_fraction=0.5,
    )
    assert ev._primary_model_name == "test_primary"
    assert len(ev._shadow_configs) == 1
    assert ev._traffic_fraction == 0.5


@pytest.mark.asyncio
async def test_traffic_fraction_blocks_all():
    ev = ShadowEvaluator()
    ev.configure(traffic_fraction=0.0)
    results = await ev.evaluate(
        primary_items=["a", "b"], user_id="user_1"
    )
    assert results == []


@pytest.mark.asyncio
async def test_evaluate_returns_comparisons():
    ev = ShadowEvaluator()
    primary = ["a", "b", "c"]
    shadow = FakeRecommender(["a", "x", "y"])
    ev.configure(
        primary_model_name="popularity",
        shadow_models=[{"model": shadow, "name": "test_shadow"}],
    )
    results = await ev.evaluate(
        primary_items=primary,
        user_id="user_1",
        all_items=["a", "b", "c", "x", "y"],
    )
    assert len(results) == 1
    cmp = results[0]
    assert cmp.primary_model == "popularity"
    assert cmp.shadow_model == "test_shadow"
    assert cmp.overlap_count == 1  # only "a" overlaps
    assert cmp.overlap_at_1 is True  # "a" is first in both
    assert cmp.latency_seconds >= 0


@pytest.mark.asyncio
async def test_evaluate_empty_shadow_models():
    ev = ShadowEvaluator()
    ev.configure(shadow_models=[])
    results = await ev.evaluate(
        primary_items=["a", "b"],
        user_id="user_1",
    )
    assert results == []


@pytest.mark.asyncio
async def test_evaluate_skips_none_model():
    ev = ShadowEvaluator()
    ev.configure(
        shadow_models=[{"model": None, "name": "broken_model"}],
    )
    results = await ev.evaluate(
        primary_items=["a", "b"],
        user_id="user_1",
    )
    assert results == []


@pytest.mark.asyncio
async def test_evaluate_model_throws():
    class BrokenRecommender:
        def recommend(self, candidates, k=10, user_id=None):
            raise ValueError("broken")

    ev = ShadowEvaluator()
    ev.configure(
        shadow_models=[{"model": BrokenRecommender(), "name": "broken"}],
    )
    results = await ev.evaluate(
        primary_items=["a", "b"],
        user_id="user_1",
    )
    assert results == []


@pytest.mark.asyncio
async def test_get_recent_comparisons():
    ev = ShadowEvaluator(max_recent_comparisons=10)
    ev.configure(traffic_fraction=1.0)

    shadow = FakeRecommender(["a", "b"])
    ev._shadow_configs = [{"model": shadow, "name": "shadow_1"}]

    for i in range(5):
        await ev.evaluate(primary_items=["a", "b"], user_id=f"user_{i}")

    recent = ev.get_recent_comparisons(limit=3)
    assert len(recent) == 3


@pytest.mark.asyncio
async def test_get_recent_comparisons_filter_by_model():
    ev = ShadowEvaluator(max_recent_comparisons=100)
    ev.configure(traffic_fraction=1.0)

    s1 = FakeRecommender(["a", "b"])
    s2 = FakeRecommender(["c", "d"])
    ev._shadow_configs = [
        {"model": s1, "name": "model_a"},
        {"model": s2, "name": "model_b"},
    ]

    await ev.evaluate(primary_items=["a", "b"], user_id="user_1")

    model_a_results = ev.get_recent_comparisons(shadow_model="model_a")
    assert len(model_a_results) == 1
    assert model_a_results[0].shadow_model == "model_a"

    model_b_results = ev.get_recent_comparisons(shadow_model="model_b")
    assert len(model_b_results) == 1
    assert model_b_results[0].shadow_model == "model_b"


@pytest.mark.asyncio
async def test_get_aggregate_metrics_empty():
    ev = ShadowEvaluator()
    metrics = ev.get_aggregate_metrics()
    assert metrics["total_evaluations"] == 0
    assert metrics["avg_overlap"] == 0.0


@pytest.mark.asyncio
async def test_get_aggregate_metrics_with_data():
    ev = ShadowEvaluator(max_recent_comparisons=100)
    ev.configure(traffic_fraction=1.0)

    shadow = FakeRecommender(["a", "b", "c"])
    ev._shadow_configs = [{"model": shadow, "name": "shadow_1"}]

    for i in range(10):
        await ev.evaluate(
            primary_items=["a", "b", "c"],
            user_id=f"user_{i}",
        )

    metrics = ev.get_aggregate_metrics()
    assert metrics["total_evaluations"] == 10
    assert metrics["avg_overlap"] == 3.0  # exact match
    assert metrics["overlap_at_1_rate"] == 1.0
    assert metrics["avg_latency_seconds"] >= 0


@pytest.mark.asyncio
async def test_get_aggregate_metrics_filter_by_model():
    ev = ShadowEvaluator(max_recent_comparisons=100)
    ev.configure(traffic_fraction=1.0)

    s1 = FakeRecommender(["a", "b"])
    s2 = FakeRecommender(["x", "y"])
    ev._shadow_configs = [
        {"model": s1, "name": "model_a"},
        {"model": s2, "name": "model_b"},
    ]

    for i in range(5):
        await ev.evaluate(
            primary_items=["a", "b"],
            user_id=f"user_{i}",
        )

    metrics_a = ev.get_aggregate_metrics(shadow_model="model_a")
    assert metrics_a["total_evaluations"] == 5
    assert metrics_a["avg_overlap"] == 2.0

    metrics_b = ev.get_aggregate_metrics(shadow_model="model_b")
    assert metrics_b["total_evaluations"] == 5
    assert metrics_b["avg_overlap"] == 0.0


@pytest.mark.asyncio
async def test_persist_callback_is_called():
    ev = ShadowEvaluator()
    callback = AsyncMock()
    ev.configure(
        traffic_fraction=1.0,
        shadow_models=[{"model": FakeRecommender(["a"]), "name": "shadow_1"}],
        persist_callback=callback,
    )

    await ev.evaluate(primary_items=["a"], user_id="user_1")
    callback.assert_called_once()
    args = callback.call_args[0]
    assert isinstance(args[0], ShadowComparison)
    assert args[0].shadow_model == "shadow_1"


@pytest.mark.asyncio
async def test_persist_callback_exception_does_not_crash():
    ev = ShadowEvaluator()

    def failing_callback(cmp):
        raise RuntimeError("DB unavailable")

    ev.configure(
        traffic_fraction=1.0,
        shadow_models=[{"model": FakeRecommender(["a"]), "name": "shadow_1"}],
        persist_callback=failing_callback,
    )

    results = await ev.evaluate(primary_items=["a"], user_id="user_1")
    assert len(results) == 1


@pytest.mark.asyncio
async def test_should_sample_custom():
    ev = ShadowEvaluator()

    call_count = 0

    def always_true(fraction):
        nonlocal call_count
        call_count += 1
        return True

    ev._should_sample = always_true
    ev.configure(
        traffic_fraction=0.0,
        shadow_models=[{"model": FakeRecommender(["a"]), "name": "shadow_1"}],
    )

    await ev.evaluate(primary_items=["a"], user_id="user_1")
    assert call_count == 1
