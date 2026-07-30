
import pytest

from src.baselines import RandomBaseline, PopularityBaseline
from src.evaluation import evaluate_recommender, evaluate_multiple


def _recommend(items, k, **kwargs):
    return items[:k]


class TestEvaluateRecommender:
    def test_perfect_recommender(self):
        class PerfectRecommender:
            def recommend(self, items, k, user_id=None):
                return sorted(items, key=lambda x: (x in {"i2", "i3"}), reverse=True)[
                    :k
                ]

        user_train = {"u1": {"i1"}}
        user_test = {"u1": {"i2", "i3"}}
        all_items = ["i1", "i2", "i3", "i4", "i5"]

        results = evaluate_recommender(
            PerfectRecommender(), user_train, user_test, all_items, ks=[1, 2]
        )
        assert results[1]["precision"] > 0
        assert results[2]["recall"] > 0
        assert results[2]["user_count"] == 1

    def test_all_wrong_recommender(self):
        class WrongRecommender:
            def recommend(self, items, k, user_id=None):
                return [x for x in items if x not in {"i2", "i3"}][:k]

        user_train = {"u1": {"i1"}}
        user_test = {"u1": {"i2", "i3"}}
        all_items = ["i1", "i2", "i3", "i4", "i5"]

        results = evaluate_recommender(
            WrongRecommender(), user_train, user_test, all_items, ks=[5]
        )
        assert results[5]["precision"] == pytest.approx(0.0)
        assert results[5]["recall"] == pytest.approx(0.0)

    def test_skips_users_with_no_test_items(self):
        class DummyRecommender:
            def recommend(self, items, k, user_id=None):
                return items[:k]

        user_train = {"u1": {"i1"}}
        user_test = {"u1": set(), "u2": {"i2"}}
        all_items = ["i1", "i2"]

        results = evaluate_recommender(
            DummyRecommender(), user_train, user_test, all_items, ks=[5]
        )
        assert results[5]["user_count"] == 1

    def test_averages_across_multiple_users(self):
        class TopItemsRecommender:
            def __init__(self, top_items):
                self.top_items = top_items

            def recommend(self, items, k, user_id=None):
                return [x for x in self.top_items if x in items][:k]

        recommender = TopItemsRecommender(["i1", "i2", "i3"])
        user_train = {"u1": {"i4"}, "u2": {"i4"}}
        user_test = {"u1": {"i1", "i2"}, "u2": {"i3"}}
        all_items = ["i1", "i2", "i3", "i4", "i5"]

        results = evaluate_recommender(
            recommender, user_train, user_test, all_items, ks=[2]
        )
        assert results[2]["user_count"] == 2

    def test_empty_test_users_returns_zero_metrics(self):
        class DummyRecommender:
            def recommend(self, items, k, user_id=None):
                return items[:k]

        results = evaluate_recommender(DummyRecommender(), {}, {}, ["i1", "i2"], ks=[5])
        for k in results:
            assert results[k]["precision"] == 0.0
            assert results[k]["recall"] == 0.0
            assert results[k]["user_count"] == 0


class TestEvaluateMultiple:
    def test_evaluates_all_recommenders(self):
        random_baseline = RandomBaseline()
        popularity_baseline = PopularityBaseline(
            item_scores={"i1": 10.0, "i2": 5.0, "i3": 1.0}
        )

        user_train = {"u1": {"i4"}}
        user_test = {"u1": {"i1"}}
        all_items = ["i1", "i2", "i3", "i4"]

        recommenders = {
            "random": random_baseline,
            "popularity": popularity_baseline,
        }

        results = evaluate_multiple(
            recommenders,
            user_train,
            user_test,
            all_items,
            ks=[1],
        )

        assert "random" in results
        assert "popularity" in results
        assert results["popularity"][1]["user_count"] == 1
