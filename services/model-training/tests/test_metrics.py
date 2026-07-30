import math

import pytest

from src.metrics import (
    precision_at_k,
    recall_at_k,
    dcg_at_k,
    idcg_at_k,
    ndcg_at_k,
    average_metric,
)


class TestPrecisionAtK:
    def test_all_relevant(self):
        recommended = ["a", "b", "c", "d", "e"]
        relevant = {"a", "b", "c", "d", "e"}
        assert precision_at_k(recommended, relevant, 5) == pytest.approx(1.0)

    def test_none_relevant(self):
        recommended = ["a", "b", "c"]
        relevant = {"x", "y", "z"}
        assert precision_at_k(recommended, relevant, 3) == pytest.approx(0.0)

    def test_partial_hits(self):
        recommended = ["a", "b", "c", "d"]
        relevant = {"a", "c"}
        assert precision_at_k(recommended, relevant, 4) == pytest.approx(0.5)

    def test_k_larger_than_recommendations(self):
        recommended = ["a", "b"]
        relevant = {"a"}
        assert precision_at_k(recommended, relevant, 5) == pytest.approx(0.2)

    def test_k_is_zero(self):
        assert precision_at_k(["a", "b"], {"a"}, 0) == pytest.approx(0.0)

    def test_k_negative(self):
        assert precision_at_k(["a", "b"], {"a"}, -1) == pytest.approx(0.0)

    def test_empty_recommendations(self):
        assert precision_at_k([], {"a"}, 5) == pytest.approx(0.0)

    def test_hits_at_beginning(self):
        recommended = ["a", "b", "c", "d", "e"]
        relevant = {"a"}
        assert precision_at_k(recommended, relevant, 5) == pytest.approx(0.2)
        assert precision_at_k(recommended, relevant, 1) == pytest.approx(1.0)


class TestRecallAtK:
    def test_all_relevant_retrieved(self):
        recommended = ["a", "b", "c", "d", "e"]
        relevant = {"a", "b"}
        assert recall_at_k(recommended, relevant, 5) == pytest.approx(1.0)

    def test_none_retrieved(self):
        recommended = ["a", "b", "c"]
        relevant = {"x", "y", "z"}
        assert recall_at_k(recommended, relevant, 3) == pytest.approx(0.0)

    def test_partial_retrieval(self):
        recommended = ["a", "b", "c"]
        relevant = {"a", "x", "y", "z"}
        assert recall_at_k(recommended, relevant, 3) == pytest.approx(0.25)

    def test_k_is_zero(self):
        assert recall_at_k(["a", "b"], {"a"}, 0) == pytest.approx(0.0)

    def test_empty_relevant_set(self):
        assert recall_at_k(["a", "b"], set(), 5) == pytest.approx(0.0)


class TestDCG:
    def test_perfect_dcg(self):
        recommended = ["a", "b", "c"]
        relevant = {"a", "b", "c"}
        dcg = dcg_at_k(recommended, relevant, 3)
        expected = 1.0 / 1.0 + 1.0 / 2.0 + 1.0 / (1.0 + 1.0)
        expected = 1.0 + 1.0 / 2.0 + 1.0 / (1.0 + 1.0)
        expected = 1.0 / 1.0 + 1.0 / (2.0) + 1.0 / (3.0)
        expected = 1.0 + 0.63092975357 + 0.5
        expected = 2.13092975357
        assert dcg == pytest.approx(expected, rel=1e-5)

    def test_dcg_with_misses(self):
        recommended = ["a", "x", "b"]
        relevant = {"a", "b"}
        dcg = dcg_at_k(recommended, relevant, 3)
        expected = 1.0 / 1.0 + 0.0 + 1.0 / (3.0)
        expected = 1.0 + 0.0 + 0.5
        assert dcg == pytest.approx(expected, rel=1e-5)

    def test_empty_recommendations(self):
        assert dcg_at_k([], {"a"}, 5) == pytest.approx(0.0)

    def test_k_larger_than_list(self):
        recommended = ["a"]
        relevant = {"a", "b"}
        dcg = dcg_at_k(recommended, relevant, 10)
        assert dcg == pytest.approx(1.0)


class TestIDCG:
    def test_ideal_dcg(self):
        relevant = {"a", "b", "c"}
        assert idcg_at_k(relevant, 3) == pytest.approx(2.13092975357, rel=1e-5)

    def test_k_smaller_than_relevant(self):
        relevant = {"a", "b", "c", "d", "e"}
        assert idcg_at_k(relevant, 3) == pytest.approx(2.13092975357, rel=1e-5)

    def test_k_larger_than_relevant(self):
        relevant = {"a", "b"}
        idcg = idcg_at_k(relevant, 5)
        expected = 1.0 / math.log2(2) + 1.0 / math.log2(3)
        assert idcg == pytest.approx(expected, rel=1e-5)

    def test_empty_relevant_set(self):
        assert idcg_at_k(set(), 5) == pytest.approx(0.0)


class TestNDCG:
    def test_perfect_ranking(self):
        recommended = ["a", "b", "c"]
        relevant = {"a", "b", "c"}
        assert ndcg_at_k(recommended, relevant, 3) == pytest.approx(1.0)

    def test_worst_ranking(self):
        recommended = ["x", "y", "z"]
        relevant = {"a", "b", "c"}
        assert ndcg_at_k(recommended, relevant, 3) == pytest.approx(0.0)

    def test_partial_ranking(self):
        recommended = ["a", "x", "y", "b"]
        relevant = {"a", "b"}
        ndcg = ndcg_at_k(recommended, relevant, 4)
        assert 0.0 < ndcg < 1.0

    def test_no_relevant_items(self):
        assert ndcg_at_k(["a", "b"], set(), 5) == pytest.approx(0.0)


class TestAverageMetric:
    def test_average_of_numbers(self):
        assert average_metric([1.0, 2.0, 3.0]) == pytest.approx(2.0)

    def test_empty_list(self):
        assert average_metric([]) == pytest.approx(0.0)

    def test_single_value(self):
        assert average_metric([5.0]) == pytest.approx(5.0)

    def test_with_zeros(self):
        assert average_metric([0.0, 0.0, 0.0]) == pytest.approx(0.0)
