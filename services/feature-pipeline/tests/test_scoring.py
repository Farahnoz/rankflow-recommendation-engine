import pytest
from datetime import datetime, timezone, timedelta

from src.scoring import (
    compute_base_score,
    compute_decayed_score,
    score_item,
    score_items_batch,
)


class TestComputeBaseScore:
    def test_zero_counts_returns_zero(self):
        assert compute_base_score(0, 0, 0, 0) == 0.0

    def test_views_only(self):
        score = compute_base_score(view_count=10)
        assert score == 10.0

    def test_purchases_weighted_highest(self):
        score = compute_base_score(purchase_count=2)
        assert score == 20.0  # 2 * 10

    def test_favorites_weighted(self):
        score = compute_base_score(favorite_count=5)
        assert score == 15.0  # 5 * 3

    def test_contacts_weighted(self):
        score = compute_base_score(contact_count=4)
        assert score == 20.0  # 4 * 5

    def test_combined_signals(self):
        score = compute_base_score(
            view_count=100,
            favorite_count=10,
            purchase_count=3,
            contact_count=2,
        )
        expected = 100 * 1.0 + 10 * 3.0 + 3 * 10.0 + 2 * 5.0
        assert score == pytest.approx(expected)


class TestDecayedScore:
    def test_no_decay_for_zero_days(self):
        score = compute_decayed_score(100.0, 0)
        assert score == pytest.approx(100.0)

    def test_decay_reduces_score(self):
        score = compute_decayed_score(100.0, 7)
        assert score < 100.0

    def test_decay_is_exponential(self):
        day1 = compute_decayed_score(100.0, 1)
        day7 = compute_decayed_score(100.0, 7)
        assert day7 < day1

    def test_negative_days_treated_as_zero(self):
        score = compute_decayed_score(100.0, -5)
        assert score == pytest.approx(100.0)

    def test_decay_never_negative(self):
        for days in [0, 1, 30, 365, 1000]:
            score = compute_decayed_score(100.0, days)
            assert score >= 0


class TestScoreItem:
    def test_item_with_recent_activity(self):
        now = datetime.now(timezone.utc)
        score = score_item(
            view_count=50,
            favorite_count=5,
            purchase_count=1,
            contact_count=0,
            last_event_at=now - timedelta(hours=6),
            reference_time=now,
        )
        assert score > 0

    def test_item_with_no_events(self):
        score = score_item(0, 0, 0, 0, last_event_at=None)
        assert score == 0.0

    def test_older_item_lower_score(self):
        now = datetime.now(timezone.utc)
        new_score = score_item(
            100,
            10,
            2,
            1,
            last_event_at=now - timedelta(days=1),
            reference_time=now,
        )
        old_score = score_item(
            100,
            10,
            2,
            1,
            last_event_at=now - timedelta(days=30),
            reference_time=now,
        )
        assert old_score < new_score


class TestScoreItemsBatch:
    def test_empty_list_returns_empty(self):
        assert score_items_batch([]) == []

    def test_sorts_by_score_descending(self):
        now = datetime.now(timezone.utc)
        items = [
            {
                "item_id": "a",
                "view_count": 10,
                "favorite_count": 0,
                "purchase_count": 0,
                "contact_count": 0,
                "updated_at": now - timedelta(hours=1),
            },
            {
                "item_id": "b",
                "view_count": 100,
                "favorite_count": 0,
                "purchase_count": 0,
                "contact_count": 0,
                "updated_at": now - timedelta(hours=1),
            },
        ]
        scored = score_items_batch(items, reference_time=now)
        assert len(scored) == 2
        assert scored[0]["item_id"] == "b"
        assert scored[1]["item_id"] == "a"

    def test_filters_zero_score_items(self):
        now = datetime.now(timezone.utc)
        items = [
            {
                "item_id": "a",
                "view_count": 5,
                "favorite_count": 0,
                "purchase_count": 0,
                "contact_count": 0,
                "updated_at": now - timedelta(hours=1),
            },
            {
                "item_id": "b",
                "view_count": 0,
                "favorite_count": 0,
                "purchase_count": 0,
                "contact_count": 0,
                "updated_at": None,
            },
        ]
        scored = score_items_batch(items, reference_time=now)
        assert len(scored) == 1
        assert scored[0]["item_id"] == "a"
