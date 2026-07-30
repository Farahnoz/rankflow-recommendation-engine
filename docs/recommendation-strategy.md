# Recommendation Strategy — RankFlow

## 1. Overview

RankFlow implements a tiered recommendation architecture:

1. **Fallback** — Returns popular items when model/cache unavailable.
2. **Popularity Baseline** — Returns globally popular items based on event counts.
3. **Logistic Regression / GBDT** — Feature-based personalized ranking.
4. **Collaborative Filtering** — Matrix factorization for user-item interactions.
5. **Sequential / Graph-Based** (future) — Session-aware and graph-based recommendations.

## 2. Model Comparison

| Strategy | Personalization | Cold Start | Training Time | Inference Time | Complexity |
|---|---|---|---|---|---|
| Popularity | None | Excellent | None | O(1) | Trivial |
| Logistic Regression | Moderate | Good | Medium | O(features) | Low |
| Gradient Boosting | High | Moderate | Long | O(trees * depth) | Medium |
| Collaborative Filtering | High | Poor | Medium | O(latent_factors) | Medium |
| Sequential / Graph | Very High | Poor | Long | O(graph) | High |

## 3. Popularity Baseline

### Scoring Function

```
popularity(item) = w1 * view_count + w2 * favorite_count + w3 * purchase_count + w4 * contact_count
```

Weights are tuned per domain. For the vehicle marketplace:

| Signal | Weight | Rationale |
|---|---|---|
| view_count | 1.0 | Base engagement signal |
| favorite_count | 3.0 | Strong interest signal |
| purchase_count | 10.0 | Strongest conversion signal |
| contact_count | 5.0 | High intent signal |

### Time Decay

```
decayed_score(item) = popularity(item) * exp(-lambda * days_since_last_event)
```

Where `lambda` controls the decay rate (default: 0.05).

## 4. Logistic Regression Model

### Features

**User Features:**
- Log-transformed counts: views, favorites, purchases, searches
- Session frequency (events per session)
- Category preference vector (normalized)
- Recency features (hours since last view, last purchase)

**Item Features:**
- Log-transformed counts: views, favorites, purchases, contacts
- Item age (days since creation)
- Category match with user preference

**Cross Features:**
- User-item category match indicator
- User has viewed item before (binary)

### Training

- Framework: scikit-learn `LogisticRegression` or `SGDClassifier`
- Loss: log loss
- Regularization: L2 (Ridge)
- Evaluation: Precision@K, Recall@K, NDCG@K

## 5. Collaborative Filtering

### Approach

- Matrix factorization via `Surprise` or custom `scikit-learn` implementation.
- Latent factors: 20–50 (configurable).
- Training: ALS (Alternating Least Squares) or SGD.
- Cold start: Fall back to popularity baseline for new users/items.

## 6. Evaluation Protocol

### Offline Evaluation

```
Dataset split: 80% train, 10% validation, 10% test (temporal split)
Metrics:       Precision@5, Recall@5, NDCG@5, Precision@10, Recall@10, NDCG@10
Baseline:      Random recommendation -> Popularity -> Trained models
```

### Online Evaluation (Future)

- A/B testing via shadow deployment.
- Compare model versions side-by-side.
- Track online metrics: CTR, conversion rate, engagement lift.

## 7. Serving Strategy

```
Request for user U:
1. Check Redis cache for cached recommendations -> return if hit
2. Load user features from Redis (or PostgreSQL if miss)
3. Select model based on model version config
4. Score candidate items
5. Rank by score descending
6. Cache result in Redis
7. Return top-K items
```

Falls back to the popularity baseline if:
- User has no features (cold start).
- Model is unavailable.
- Redis is unavailable.

### Implemented (M7)
- **Model version pinning**: `model_versions.is_active` boolean — one version per model can be promoted to active.
- **Model activation API**: `POST /api/v1/models/{model_name}/versions/{version_tag}/activate` deactivates all other versions and sets the target as active. On activation, the model loader cache is cleared so the next request picks up the new model.
- **Shadow deployment**: The `/api/v1/popular` endpoint runs shadow models (logistic_regression, gradient_boosting, svd_collaborative_filtering) alongside the popularity baseline on every request with a `user_id`. Configurable `traffic_fraction` controls the percentage of requests that trigger shadow evaluation.
- **Persistent comparison storage**: `shadow_comparison_results` table stores every shadow evaluation outcome (overlap, latency, rank overlap at 1).
- **In-memory comparison ring buffer**: `ShadowEvaluator` keeps a ring buffer (default 1000 entries) of recent comparisons for sub-millisecond aggregate queries.
- **A/B evaluation metrics endpoint**: `GET /api/v1/evaluation/metrics` returns aggregate metrics (avg overlap, avg latency, overlap@1 rate, divergence count) overall and per model. `GET /api/v1/evaluation/comparisons` returns detailed recent comparison records.
- **Prometheus metrics**: `rankflow_shadow_requests_total`, `rankflow_shadow_divergence_total`, `rankflow_shadow_latency_seconds` tracked per shadow model.

## 8. Implementation Status (M6)

### Implemented (M0–M4)
- **Feature pipeline** (`services/feature-pipeline/`): Batch job reads `raw_events`, aggregates counts by item, scores with time decay, upserts to `item_features` table **and writes to Redis hashes** for low-latency online serving.
- **Scoring function** (`scoring.py`): `compute_base_score()` with configurable weights, `compute_decayed_score()` with exponential time decay (`lambda = 0.05`).
- **Ranking API** (`apps/ranking-api/`): `GET /api/v1/popular?limit=N` returns top-K scored items from PostgreSQL, cached in Redis for 5 minutes.
- **Redis caching**: Cache-aside pattern with three cache tiers:
  - `popular:items` — popular item list (TTL 300s, LRU eviction)
  - `feature:item:{item_id}` — individual item feature hashes (TTL 3600s, LRU eviction)
- **Prometheus metrics**: Cache hit/miss counters (`cache_hits_total`, `cache_misses_total`, `cache_requests_total`) exposed at `GET /metrics` with labels `service` and `cache`.
- **Online item features**: `GET /api/v1/item-features/{item_id}` reads from Redis hash first, falls back to PostgreSQL on cache miss. Batch variant `get_item_features_batch()` for multi-item lookups.
- **Graceful degradation**: All Redis operations wrapped in try/catch. Falls back to PostgreSQL if Redis is unavailable.

### Implemented (M5)
- **Offline evaluation pipeline** (`services/model-training/`): Temporal train/test split, Precision@K, Recall@K, NDCG@K computation, baseline comparison.
- **Temporal split**: Events sorted by timestamp, split at a cutoff point. Supports `split_by_ratio` and `split_by_date` strategies.
- **Metrics**: `precision_at_k`, `recall_at_k`, `dcg_at_k`, `idcg_at_k`, `ndcg_at_k` with edge case handling (empty sets, zero K, negative K).
- **Baselines**:
  - `RandomBaseline`: Randomly orders items (deterministic with seed).
  - `PopularityBaseline`: Orders by `popularity_score` from `item_features` table.
- **Report generation**: Text summary (formatted table) and JSON report with rounded metrics, cutoff date, and config metadata.

### Implemented (M6)
- **Feature engineering** (`features.py`): `build_user_features()`, `build_item_features()`, `build_user_item_pair_features()` extract 14 features (7 user + 7 item) from raw events. `FeatureEncoder` provides `StandardScaler` normalization.
- **Logistic Regression** (`models/logistic.py`): `LogisticRecommender` trains on user-item pair features with negative sampling (`negative_ratio=1.0`). Scores interact via `predict_proba` class-1 probability.
- **Gradient Boosting** (`models/gbdt.py`): `GBDTRecommender` uses `HistGradientBoostingClassifier` (fast, handles missing values). Same feature pipeline as LR.
- **Collaborative Filtering** (`models/collaborative.py`): `SVDRecommender` builds a user-item interaction matrix, factorizes with `TruncatedSVD` (20 latent factors). Predicts user-item affinity with bias terms (global mean + user bias + item bias + dot product).
- **All models** implement the `Recommender` protocol with `recommend(items, k, user_id=None)` — pass `user_id` for personalized ranking, omit for popularity-style fallback.
- **108 unit tests** covering features, all 3 models, evaluation orchestration, and graceful fallbacks (unknown users, empty training sets).

### Scoring Details
```
base_score = 1.0 * views + 3.0 * favorites + 10.0 * purchases + 5.0 * contacts
final_score = base_score * exp(-0.05 * days_since_last_event)
```

### Commands
```bash
make feature-pipeline-run       # Run batch scoring (writes to DB + Redis)
make evaluation-run              # Run offline evaluation (requires DB with events)
make model-training-test         # Run evaluation tests

# Query popular items:
curl "http://localhost:8000/api/v1/popular?limit=10"
# Query individual item features:
curl "http://localhost:8000/api/v1/item-features/veh_1"
# View Prometheus metrics:
curl "http://localhost:8000/metrics"
```
