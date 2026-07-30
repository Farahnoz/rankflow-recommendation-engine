from fastapi.testclient import TestClient
from src.main import app
from src.shadow import ShadowEvaluator

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"


def test_ready():
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_metrics_endpoint():
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "text/plain" in r.headers.get("content-type", "")


def test_popular_returns_valid_structure():
    r = client.get("/api/v1/popular?limit=5")
    assert r.status_code in (200, 503)
    if r.status_code == 200:
        data = r.json()
        assert "items" in data
        assert data["model"] == "popularity"
        assert len(data["items"]) <= 5
        if data["count"] > 0:
            item = data["items"][0]
            assert "item_id" in item
            assert "score" in item


def test_popular_invalid_limit():
    r = client.get("/api/v1/popular?limit=0")
    assert r.status_code == 422

    r = client.get("/api/v1/popular?limit=200")
    assert r.status_code == 422


def test_item_features_not_found():
    r = client.get("/api/v1/item-features/nonexistent_item")
    assert r.status_code in (404, 503)


def test_item_features_valid_structure_when_found():
    r = client.get("/api/v1/item-features/veh_1")
    if r.status_code == 200:
        data = r.json()
        assert "item_id" in data
        assert "view_count" in data
        assert "favorite_count" in data
        assert "purchase_count" in data
        assert "contact_count" in data
        assert "score" in data


def test_list_models_endpoint():
    r = client.get("/api/v1/models")
    assert r.status_code in (200, 503)


def test_list_model_versions_endpoint():
    r = client.get("/api/v1/models/popularity/versions")
    assert r.status_code in (200, 503)


def test_activate_version_not_found():
    r = client.post("/api/v1/models/test_model/versions/v1/activate")
    assert r.status_code in (404, 503)


def test_evaluation_metrics_endpoint():
    r = client.get("/api/v1/evaluation/metrics")
    assert r.status_code in (200, 503)


def test_evaluation_comparisons_endpoint():
    r = client.get("/api/v1/evaluation/comparisons")
    assert r.status_code in (200, 503)


def test_evaluation_metrics_with_shadow_evaluator(monkeypatch):
    ev = ShadowEvaluator(max_recent_comparisons=100)

    class FakeRecommender:
        def recommend(self, candidates, k=10, user_id=None):
            return candidates[:k]

    ev.configure(
        traffic_fraction=1.0,
        shadow_models=[
            {"model": FakeRecommender(), "name": "logistic_regression"},
            {"model": FakeRecommender(), "name": "gradient_boosting"},
        ],
    )

    import src.main as main_module

    monkeypatch.setattr(main_module, "_shadow_evaluator", ev)

    r = client.get("/api/v1/evaluation/metrics")
    assert r.status_code == 200
    data = r.json()
    assert "overall" in data
    assert data["overall"]["total_evaluations"] == 0
    assert len(data["per_model"]) >= 2


def test_evaluation_comparisons_with_shadow_evaluator(monkeypatch):
    ev = ShadowEvaluator(max_recent_comparisons=100)

    class FakeRecommender:
        def recommend(self, candidates, k=10, user_id=None):
            return candidates[:k]

    ev.configure(
        traffic_fraction=1.0,
        shadow_models=[{"model": FakeRecommender(), "name": "test_model"}],
    )

    import src.main as main_module

    monkeypatch.setattr(main_module, "_shadow_evaluator", ev)

    r = client.get("/api/v1/evaluation/comparisons?limit=5")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
