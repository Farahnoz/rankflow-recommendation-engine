from datetime import datetime, timezone


from src.features import (
    build_user_features,
    build_item_features,
    build_user_item_pair_features,
    FEATURE_NAMES,
)
from src.split import Event


def _event(user_id, item_id, event_type, day_offset=0):
    ts = datetime(2026, 7, 1, tzinfo=timezone.utc).replace(day=1 + day_offset)
    return Event(user_id=user_id, item_id=item_id, event_type=event_type, timestamp=ts)


REF_TIME = datetime(2026, 7, 15, tzinfo=timezone.utc)


class TestBuildUserFeatures:
    def test_single_user_single_event(self):
        events = [_event("u1", "i1", "item_view")]
        features = build_user_features(events, reference_time=REF_TIME)
        assert "u1" in features
        assert features["u1"]["total_events"] == 1.0
        assert features["u1"]["view_count"] == 1.0
        assert features["u1"]["unique_event_types"] == 1.0

    def test_aggregates_multiple_event_types(self):
        events = [
            _event("u1", "i1", "item_view"),
            _event("u1", "i2", "favorite"),
            _event("u1", "i3", "purchase"),
        ]
        features = build_user_features(events, reference_time=REF_TIME)
        assert features["u1"]["total_events"] == 3.0
        assert features["u1"]["view_count"] == 1.0
        assert features["u1"]["favorite_count"] == 1.0
        assert features["u1"]["purchase_count"] == 1.0

    def test_multiple_users(self):
        events = [
            _event("u1", "i1", "item_view"),
            _event("u2", "i1", "purchase"),
        ]
        features = build_user_features(events, reference_time=REF_TIME)
        assert "u1" in features
        assert "u2" in features
        assert features["u1"]["total_events"] == 1.0
        assert features["u2"]["total_events"] == 1.0

    def test_hours_since_last_event(self):
        events = [_event("u1", "i1", "item_view", day_offset=0)]
        features = build_user_features(events, reference_time=REF_TIME)
        assert features["u1"]["hours_since_last_event"] > 0

    def test_empty_events(self):
        assert build_user_features([], reference_time=REF_TIME) == {}


class TestBuildItemFeatures:
    def test_single_item_counts(self):
        events = [
            _event("u1", "i1", "item_view"),
            _event("u2", "i1", "favorite"),
        ]
        features = build_item_features(events, reference_time=REF_TIME)
        assert features["i1"]["view_count"] == 1.0
        assert features["i1"]["favorite_count"] == 1.0
        assert features["i1"]["total_events"] == 2.0

    def test_popularity_score_included(self):
        events = [_event("u1", "i1", "item_view")]
        features = build_item_features(
            events, item_scores={"i1": 42.0}, reference_time=REF_TIME
        )
        assert features["i1"]["popularity_score"] == 42.0

    def test_missing_popularity_defaults_to_zero(self):
        events = [_event("u1", "i1", "item_view")]
        features = build_item_features(events, reference_time=REF_TIME)
        assert features["i1"]["popularity_score"] == 0.0

    def test_empty_events(self):
        assert build_item_features([], reference_time=REF_TIME) == {}


class TestBuildUserItemPairFeatures:
    def test_returns_expected_feature_count(self):
        user_features = {
            "u1": {
                "total_events": 5.0,
                "view_count": 3.0,
                "favorite_count": 1.0,
                "purchase_count": 0.0,
                "contact_count": 1.0,
                "unique_event_types": 3.0,
                "hours_since_last_event": 12.0,
            }
        }
        item_features = {
            "i1": {
                "view_count": 10.0,
                "favorite_count": 2.0,
                "purchase_count": 1.0,
                "contact_count": 0.0,
                "total_events": 13.0,
                "hours_since_last_event": 24.0,
                "popularity_score": 50.0,
            }
        }

        vector = build_user_item_pair_features("u1", "i1", user_features, item_features)
        assert len(vector) == len(FEATURE_NAMES)

    def test_missing_user_defaults_to_zero(self):
        item_features = {
            "i1": {
                "view_count": 1.0,
                "favorite_count": 0.0,
                "purchase_count": 0.0,
                "contact_count": 0.0,
                "total_events": 1.0,
                "hours_since_last_event": 1.0,
                "popularity_score": 0.0,
            }
        }
        vector = build_user_item_pair_features("u1", "i1", {}, item_features)
        assert all(v == 0.0 for v in vector[:7])

    def test_missing_item_defaults_to_zero(self):
        user_features = {
            "u1": {
                "total_events": 1.0,
                "view_count": 1.0,
                "favorite_count": 0.0,
                "purchase_count": 0.0,
                "contact_count": 0.0,
                "unique_event_types": 1.0,
                "hours_since_last_event": 0.0,
            }
        }
        vector = build_user_item_pair_features("u1", "i1", user_features, {})
        assert all(v == 0.0 for v in vector[7:])

    def test_specific_values(self):
        user_features = {
            "u1": {
                "total_events": 5.0,
                "view_count": 3.0,
                "favorite_count": 1.0,
                "purchase_count": 0.0,
                "contact_count": 1.0,
                "unique_event_types": 3.0,
                "hours_since_last_event": 12.0,
            }
        }
        item_features = {
            "i1": {
                "view_count": 10.0,
                "favorite_count": 2.0,
                "purchase_count": 1.0,
                "contact_count": 0.0,
                "total_events": 13.0,
                "hours_since_last_event": 24.0,
                "popularity_score": 50.0,
            }
        }

        vector = build_user_item_pair_features("u1", "i1", user_features, item_features)
        assert vector[0] == 5.0  # user_total_events
        assert vector[1] == 3.0  # user_view_count
        assert vector[7] == 10.0  # item_view_count
        assert vector[13] == 50.0  # item_popularity_score
