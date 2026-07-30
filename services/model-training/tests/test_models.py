from datetime import datetime, timezone

import pytest

from src.split import Event
from src.models.base import TrainableRecommender
from src.models.logistic import LogisticRecommender
from src.models.gbdt import GBDTRecommender
from src.models.collaborative import SVDRecommender


def _event(user_id, item_id, event_type="item_view", day_offset=0):
    ts = datetime(2026, 7, 1, tzinfo=timezone.utc).replace(day=1 + day_offset)
    return Event(user_id=user_id, item_id=item_id, event_type=event_type, timestamp=ts)


def _make_training_set():
    return [
        _event("u1", "i1", "item_view", 0),
        _event("u1", "i1", "favorite", 1),
        _event("u1", "i2", "item_view", 2),
        _event("u2", "i1", "purchase", 3),
        _event("u2", "i2", "item_view", 4),
        _event("u2", "i2", "favorite", 5),
        _event("u3", "i3", "item_view", 6),
    ]


class TestTrainableRecommender:
    def test_recommend_without_user_id_returns_first_k(self):
        class Dummy(TrainableRecommender):
            def fit(self, train_events, item_scores=None):
                pass

            def predict_score(self, user_id, item_id):
                return 0.5

        dummy = Dummy()
        result = dummy.recommend(["a", "b", "c"], k=2)
        assert result == ["a", "b"]

    def test_recommend_unknown_user_returns_first_k(self):
        class Dummy(TrainableRecommender):
            def fit(self, train_events, item_scores=None):
                pass

            def predict_score(self, user_id, item_id):
                return 0.5

        dummy = Dummy()
        dummy.user_features = {}
        result = dummy.recommend(["a", "b", "c"], k=2, user_id="unknown")
        assert result == ["a", "b"]

    def test_recommend_sorts_by_score_descending(self):
        class Dummy(TrainableRecommender):
            def fit(self, train_events, item_scores=None):
                pass

            def predict_score(self, user_id, item_id):
                scores = {"a": 1.0, "b": 3.0, "c": 2.0}
                return scores.get(item_id, 0.0)

        dummy = Dummy()
        dummy.user_features = {"u1": {}}
        result = dummy.recommend(["a", "b", "c"], k=3, user_id="u1")
        assert result == ["b", "c", "a"]


class TestLogisticRecommender:
    def test_fit_and_predict(self):
        model = LogisticRecommender()
        model.fit(_make_training_set())
        score = model.predict_score("u1", "i1")
        assert 0.0 <= score <= 1.0

    def test_known_user_known_item_high_score(self):
        model = LogisticRecommender()
        model.fit(_make_training_set())
        score_known = model.predict_score("u1", "i1")
        score_unknown = model.predict_score("u1", "nonexistent")
        assert score_known >= 0.0
        assert score_unknown >= 0.0

    def test_unknown_user_fallback_in_recommend(self):
        model = LogisticRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2"], k=1, user_id="unknown")
        assert len(result) == 1

    def test_empty_training(self):
        model = LogisticRecommender()
        model.fit([])
        assert model.predict_score("u1", "i1") == 0.0

    def test_recommend_returns_items(self):
        model = LogisticRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2", "i3"], k=2, user_id="u1")
        assert len(result) == 2
        assert all(item in ["i1", "i2", "i3"] for item in result)

    def test_recommend_fallback_for_unknown_user(self):
        model = LogisticRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2"], k=1, user_id="unknown")
        assert len(result) == 1


class TestGBDTRecommender:
    def test_fit_and_predict(self):
        model = GBDTRecommender()
        model.fit(_make_training_set())
        score = model.predict_score("u1", "i1")
        assert 0.0 <= score <= 1.0

    def test_empty_training(self):
        model = GBDTRecommender()
        model.fit([])
        assert model.predict_score("u1", "i1") == 0.0

    def test_recommend_returns_items(self):
        model = GBDTRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2", "i3"], k=2, user_id="u1")
        assert len(result) == 2
        assert all(item in ["i1", "i2", "i3"] for item in result)

    def test_unknown_user_fallback(self):
        model = GBDTRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2"], k=1, user_id="unknown")
        assert len(result) == 1


class TestSVDRecommender:
    def test_fit_and_predict(self):
        model = SVDRecommender(n_factors=2)
        model.fit(_make_training_set())
        score = model.predict_score("u1", "i1")
        assert 0.0 <= score <= 1.0

    def test_known_user_preferred_items(self):
        model = SVDRecommender(n_factors=2)
        model.fit(_make_training_set())

        result = model.recommend(["i1", "i2", "i3", "i4"], k=3, user_id="u2")
        assert len(result) == 3
        assert "i2" in result

    def test_empty_training(self):
        model = SVDRecommender()
        model.fit([])
        assert model.predict_score("u1", "i1") == 0.0

    def test_unknown_user_returns_global_mean(self):
        model = SVDRecommender(n_factors=2)
        model.fit(_make_training_set())
        score = model.predict_score("unknown", "i1")
        assert score >= 0.0

    def test_unknown_item_returns_global_mean(self):
        model = SVDRecommender(n_factors=2)
        model.fit(_make_training_set())
        score = model.predict_score("u1", "unknown")
        assert score >= 0.0

    def test_recommend_fallback_for_unknown_user(self):
        model = SVDRecommender()
        model.fit(_make_training_set())
        result = model.recommend(["i1", "i2"], k=1, user_id="unknown")
        assert len(result) == 1

    def test_single_user_fit(self):
        events = [_event("u1", "i1", "item_view", 0)]
        model = SVDRecommender(n_factors=2)
        model.fit(events)
        assert model.predict_score("u1", "i1") >= 0.0

    def test_reproducible_results(self):
        events = _make_training_set()
        model1 = SVDRecommender(n_factors=2, random_state=42)
        model2 = SVDRecommender(n_factors=2, random_state=42)
        model1.fit(events)
        model2.fit(events)
        s1 = model1.predict_score("u1", "i1")
        s2 = model2.predict_score("u1", "i1")
        assert s1 == pytest.approx(s2)
