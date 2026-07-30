"""
Shadow deployment — runs a secondary model alongside the primary
to collect comparison metrics without affecting user-facing results.

Supports:
- Traffic fraction (only evaluate on a % of requests)
- In-memory ring buffer of recent comparisons
- Optional DB persistence via callback
- Prometheus metrics for divergence and latency
"""

from __future__ import annotations

import random
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Optional

import structlog
from prometheus_client import Counter, Histogram

logger = structlog.get_logger()

shadow_requests = Counter(
    "rankflow_shadow_requests_total",
    "Total shadow evaluation requests",
    labelnames=["shadow_model", "primary_model"],
)
shadow_divergence = Counter(
    "rankflow_shadow_divergence_total",
    "Shadow recommendations that differ from primary",
    labelnames=["shadow_model", "primary_model"],
)
shadow_latency = Histogram(
    "rankflow_shadow_latency_seconds",
    "Shadow model inference latency",
    labelnames=["shadow_model"],
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0],
)


@dataclass
class ShadowComparison:
    primary_model: str
    shadow_model: str
    primary_items: list[str]
    shadow_items: list[str]
    overlap_count: int
    overlap_at_1: bool
    latency_seconds: float


def default_should_sample(fraction: float) -> bool:
    return random.random() < fraction


class ShadowEvaluator:
    def __init__(self, max_recent_comparisons: int = 1000):
        self._primary_model_name: str = "popularity"
        self._shadow_configs: list[dict[str, Any]] = []
        self._traffic_fraction: float = 1.0
        self._should_sample: Callable[[float], bool] = default_should_sample
        self._recent_comparisons: deque[ShadowComparison] = deque(
            maxlen=max_recent_comparisons
        )
        self._persist_callback: Optional[Callable[[ShadowComparison], Any]] = None

    def configure(
        self,
        primary_model_name: str = "popularity",
        shadow_models: Optional[list[dict[str, Any]]] = None,
        traffic_fraction: float = 1.0,
        persist_callback: Optional[Callable[[ShadowComparison], Any]] = None,
    ):
        self._primary_model_name = primary_model_name
        self._shadow_configs = shadow_models or []
        self._traffic_fraction = max(0.0, min(1.0, traffic_fraction))
        self._persist_callback = persist_callback

    async def evaluate(
        self,
        primary_items: list[str],
        user_id: Optional[str] = None,
        all_items: Optional[list[str]] = None,
    ) -> list[ShadowComparison]:
        if not self._should_sample(self._traffic_fraction):
            return []

        results: list[ShadowComparison] = []

        for cfg in self._shadow_configs:
            model = cfg.get("model")
            name = cfg.get("name", "unknown")
            if model is None:
                continue

            t0 = time.monotonic()
            try:
                shadow_items = model.recommend(
                    all_items or primary_items,
                    k=len(primary_items),
                    user_id=user_id,
                )
            except Exception as e:
                logger.warning("shadow_recommend_failed", model=name, error=str(e))
                continue
            latency = time.monotonic() - t0

            shadow_latency.labels(shadow_model=name).observe(latency)
            shadow_requests.labels(
                shadow_model=name, primary_model=self._primary_model_name
            ).inc()

            overlap = set(primary_items) & set(shadow_items)
            cmp = ShadowComparison(
                primary_model=self._primary_model_name,
                shadow_model=name,
                primary_items=primary_items,
                shadow_items=shadow_items,
                overlap_count=len(overlap),
                overlap_at_1=(
                    len(primary_items) > 0 and primary_items[0] == shadow_items[0]
                ),
                latency_seconds=latency,
            )

            if cmp.overlap_count < len(primary_items):
                shadow_divergence.labels(
                    shadow_model=name, primary_model=self._primary_model_name
                ).inc()

            self._recent_comparisons.append(cmp)

            if self._persist_callback:
                try:
                    await self._persist_callback(cmp)
                except Exception as e:
                    logger.warning(
                        "shadow_persist_failed",
                        model=name,
                        error=str(e),
                    )

            results.append(cmp)

        return results

    def get_recent_comparisons(
        self,
        limit: int = 100,
        shadow_model: Optional[str] = None,
    ) -> list[ShadowComparison]:
        results = list(self._recent_comparisons)
        if shadow_model:
            results = [c for c in results if c.shadow_model == shadow_model]
        return results[-limit:]

    def get_aggregate_metrics(
        self,
        shadow_model: Optional[str] = None,
    ) -> dict[str, Any]:
        comparisons = list(self._recent_comparisons)
        if shadow_model:
            comparisons = [c for c in comparisons if c.shadow_model == shadow_model]

        if not comparisons:
            return {
                "total_evaluations": 0,
                "avg_overlap": 0.0,
                "avg_latency_seconds": 0.0,
                "overlap_at_1_rate": 0.0,
                "total_divergence": 0,
            }

        total = len(comparisons)
        avg_overlap = sum(c.overlap_count for c in comparisons) / total
        avg_latency = sum(c.latency_seconds for c in comparisons) / total
        overlap_at_1_count = sum(1 for c in comparisons if c.overlap_at_1)
        total_divergence = sum(
            1 for c in comparisons if c.overlap_count < len(c.primary_items)
        )

        return {
            "total_evaluations": total,
            "avg_overlap": round(avg_overlap, 4),
            "avg_latency_seconds": round(avg_latency, 4),
            "overlap_at_1_rate": round(overlap_at_1_count / total, 4),
            "total_divergence": total_divergence,
        }
