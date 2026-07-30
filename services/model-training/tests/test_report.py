import json


from src.report import generate_summary, generate_json_report, format_metric


class TestFormatMetric:
    def test_formats_to_four_decimals(self):
        assert format_metric(0.12345) == "0.1235"

    def test_zero(self):
        assert format_metric(0.0) == "0.0000"

    def test_one(self):
        assert format_metric(1.0) == "1.0000"


class TestGenerateSummary:
    def test_contains_model_names(self):
        results = {
            "random": {
                5: {"precision": 0.1, "recall": 0.2, "ndcg": 0.15, "user_count": 10}
            },
            "popularity": {
                5: {"precision": 0.3, "recall": 0.4, "ndcg": 0.35, "user_count": 10}
            },
        }
        summary = generate_summary(results, cutoff_date="2026-07-01")
        assert "random" in summary
        assert "popularity" in summary
        assert "2026-07-01" in summary
        assert "RANKFLOW OFFLINE EVALUATION REPORT" in summary

    def test_includes_metrics_in_output(self):
        results = {
            "test": {
                1: {"precision": 0.5, "recall": 0.5, "ndcg": 1.0, "user_count": 5}
            },
        }
        summary = generate_summary(results)
        assert "0.5000" in summary
        assert "1.0000" in summary
        assert "5" in summary

    def test_empty_results(self):
        summary = generate_summary({})
        assert "RANKFLOW OFFLINE EVALUATION REPORT" in summary


class TestGenerateJsonReport:
    def test_includes_expected_keys(self):
        results = {
            "random": {
                5: {"precision": 0.1, "recall": 0.2, "ndcg": 0.15, "user_count": 10}
            },
        }
        report_json = generate_json_report(results, cutoff_date="2026-07-01")
        report = json.loads(report_json)
        assert report["pipeline"] == "offline_evaluation"
        assert report["cutoff_date"] == "2026-07-01"
        assert "models" in report
        assert "random" in report["models"]

    def test_rounds_metrics_to_six_decimals(self):
        results = {
            "m": {
                5: {
                    "precision": 0.123456789,
                    "recall": 0.987654321,
                    "ndcg": 0.5,
                    "user_count": 3,
                }
            },
        }
        report = json.loads(generate_json_report(results))
        prec = report["models"]["m"]["5"]["precision"]
        assert abs(prec - 0.123457) < 1e-5

    def test_empty_results(self):
        report = json.loads(generate_json_report({}))
        assert report["models"] == {}

    def test_includes_config(self):
        results = {
            "m": {1: {"precision": 0.0, "recall": 0.0, "ndcg": 0.0, "user_count": 0}}
        }
        report = json.loads(generate_json_report(results, config={"test_ratio": 0.2}))
        assert report["config"]["test_ratio"] == 0.2
