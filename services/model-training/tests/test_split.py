from datetime import datetime, timezone

import pytest

from src.split import (
    Event,
    temporal_split_by_ratio,
    temporal_split_by_date,
    extract_user_interactions,
    extract_unique_items,
)


def _make_event(
    user_id: str, item_id: str, days_offset: int, event_type: str = "item_view"
):
    ts = datetime(2026, 7, 1, tzinfo=timezone.utc).replace(day=1 + days_offset)
    return Event(user_id=user_id, item_id=item_id, event_type=event_type, timestamp=ts)


class TestTemporalSplitByRatio:
    def test_splits_correctly(self):
        events = [_make_event("u1", "i1", i) for i in range(10)]
        split = temporal_split_by_ratio(events, test_ratio=0.2)
        assert len(split.train_events) == 8
        assert len(split.test_events) == 2
        for train_ev in split.train_events:
            assert train_ev.timestamp < split.cutoff_date
        for test_ev in split.test_events:
            assert test_ev.timestamp >= split.cutoff_date

    def test_empty_events_raises(self):
        with pytest.raises(ValueError, match="must not be empty"):
            temporal_split_by_ratio([], test_ratio=0.2)

    def test_invalid_ratio_raises(self):
        events = [_make_event("u1", "i1", 0)]
        with pytest.raises(ValueError, match="test_ratio"):
            temporal_split_by_ratio(events, test_ratio=0.0)
        with pytest.raises(ValueError, match="test_ratio"):
            temporal_split_by_ratio(events, test_ratio=1.0)
        with pytest.raises(ValueError, match="test_ratio"):
            temporal_split_by_ratio(events, test_ratio=-0.1)

    def test_preserves_order(self):
        events = [
            _make_event("u1", "i1", 5),
            _make_event("u1", "i1", 1),
            _make_event("u1", "i1", 10),
        ]
        split = temporal_split_by_ratio(events, test_ratio=0.3)
        train_times = [e.timestamp for e in split.train_events]
        test_times = [e.timestamp for e in split.test_events]
        assert all(
            train_times[i] <= train_times[i + 1] for i in range(len(train_times) - 1)
        )
        assert all(
            test_times[i] <= test_times[i + 1] for i in range(len(test_times) - 1)
        )

    def test_single_event_uses_all_as_train(self):
        events = [_make_event("u1", "i1", 0)]
        split = temporal_split_by_ratio(events, test_ratio=0.2)
        assert len(split.train_events) == 1
        assert len(split.test_events) == 0


class TestTemporalSplitByDate:
    def test_splits_at_cutoff(self):
        events = [_make_event("u1", "i1", i) for i in range(5)]
        cutoff = datetime(2026, 7, 3, tzinfo=timezone.utc)
        split = temporal_split_by_date(events, cutoff)
        assert len(split.train_events) == 2
        assert len(split.test_events) == 3

    def test_empty_events_raises(self):
        with pytest.raises(ValueError, match="must not be empty"):
            temporal_split_by_date([], datetime.now(timezone.utc))

    def test_all_before_cutoff(self):
        events = [_make_event("u1", "i1", 1), _make_event("u1", "i1", 2)]
        cutoff = datetime(2026, 7, 10, tzinfo=timezone.utc)
        split = temporal_split_by_date(events, cutoff)
        assert len(split.train_events) == 2
        assert len(split.test_events) == 0

    def test_all_after_cutoff(self):
        events = [_make_event("u1", "i1", 10), _make_event("u1", "i1", 15)]
        cutoff = datetime(2026, 7, 5, tzinfo=timezone.utc)
        split = temporal_split_by_date(events, cutoff)
        assert len(split.train_events) == 0
        assert len(split.test_events) == 2


class TestExtractUserInteractions:
    def test_returns_user_item_sets(self):
        events = [
            _make_event("u1", "i1", 0),
            _make_event("u1", "i2", 1),
            _make_event("u2", "i1", 2),
        ]
        interactions = extract_user_interactions(events)
        assert interactions == {
            "u1": {"i1", "i2"},
            "u2": {"i1"},
        }

    def test_deduplicates_items_per_user(self):
        events = [
            _make_event("u1", "i1", 0),
            _make_event("u1", "i1", 1),
        ]
        interactions = extract_user_interactions(events)
        assert interactions["u1"] == {"i1"}

    def test_empty_events(self):
        assert extract_user_interactions([]) == {}

    def test_filters_by_event_type(self):
        events = [
            _make_event("u1", "i1", 0, "item_view"),
            _make_event("u1", "i2", 1, "favorite"),
            _make_event("u1", "i3", 2, "purchase"),
        ]
        relevant = frozenset({"item_view", "favorite"})
        interactions = extract_user_interactions(events, relevant_event_types=relevant)
        assert interactions["u1"] == {"i1", "i2"}


class TestExtractUniqueItems:
    def test_returns_unique_items(self):
        events = [
            _make_event("u1", "i1", 0),
            _make_event("u2", "i1", 1),
            _make_event("u1", "i2", 2),
        ]
        items = extract_unique_items(events)
        assert sorted(items) == ["i1", "i2"]

    def test_preserves_order(self):
        events = [
            _make_event("u1", "b", 0),
            _make_event("u1", "a", 1),
            _make_event("u1", "c", 2),
        ]
        items = extract_unique_items(events)
        assert items == ["b", "a", "c"]

    def test_empty_events(self):
        assert extract_unique_items([]) == []
