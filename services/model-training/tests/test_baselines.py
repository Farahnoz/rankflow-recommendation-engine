import random


from src.baselines import RandomBaseline, PopularityBaseline


class TestRandomBaseline:
    def test_returns_k_items(self):
        baseline = RandomBaseline()
        items = ["a", "b", "c", "d", "e"]
        result = baseline.recommend(items, k=3, rng=random.Random(42))
        assert len(result) == 3

    def test_returns_subset_of_items(self):
        baseline = RandomBaseline()
        items = ["a", "b", "c", "d", "e"]
        result = baseline.recommend(items, k=3, rng=random.Random(42))
        assert all(item in items for item in result)
        assert len(set(result)) == 3

    def test_k_larger_than_items(self):
        baseline = RandomBaseline()
        items = ["a", "b"]
        result = baseline.recommend(items, k=10, rng=random.Random(42))
        assert len(result) == 2

    def test_k_is_zero(self):
        baseline = RandomBaseline()
        result = baseline.recommend(["a", "b"], k=0, rng=random.Random(42))
        assert result == []

    def test_deterministic_with_seed(self):
        baseline = RandomBaseline()
        items = ["a", "b", "c", "d", "e"]
        r1 = baseline.recommend(items, k=5, rng=random.Random(42))
        r2 = baseline.recommend(items, k=5, rng=random.Random(42))
        assert r1 == r2

    def test_different_seed_different_order(self):
        baseline = RandomBaseline()
        items = ["a", "b", "c", "d", "e", "f", "g", "h"]
        r1 = baseline.recommend(items, k=5, rng=random.Random(42))
        r2 = baseline.recommend(items, k=5, rng=random.Random(99))
        assert r1 != r2

    def test_empty_items(self):
        baseline = RandomBaseline()
        assert baseline.recommend([], k=5, rng=random.Random(42)) == []


class TestPopularityBaseline:
    def test_returns_top_k_by_score(self):
        scores = {"a": 10.0, "b": 5.0, "c": 1.0, "d": 8.0}
        baseline = PopularityBaseline(item_scores=scores)
        result = baseline.recommend(["a", "b", "c", "d"], k=2)
        assert result == ["a", "d"]

    def test_handles_missing_items_as_zero(self):
        scores = {"a": 10.0}
        baseline = PopularityBaseline(item_scores=scores)
        result = baseline.recommend(["a", "b", "c"], k=2)
        assert result == ["a", "b"]

    def test_k_larger_than_items(self):
        scores = {"a": 5.0, "b": 3.0}
        baseline = PopularityBaseline(item_scores=scores)
        result = baseline.recommend(["a", "b"], k=10)
        assert len(result) == 2

    def test_can_be_fitted_after_construction(self):
        baseline = PopularityBaseline()
        baseline.fit({"x": 100.0, "y": 1.0, "z": 50.0})
        result = baseline.recommend(["x", "y", "z"], k=2)
        assert result == ["x", "z"]

    def test_empty_scores(self):
        baseline = PopularityBaseline(item_scores={})
        result = baseline.recommend(["a", "b", "c"], k=2)
        assert len(result) == 2

    def test_tie_breaking_by_original_order(self):
        scores = {"a": 5.0, "b": 5.0, "c": 3.0}
        baseline = PopularityBaseline(item_scores=scores)
        result = baseline.recommend(["a", "b", "c"], k=3)
        assert result[0] == "a"
        assert result[1] == "b"
