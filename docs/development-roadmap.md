# Development Roadmap — RankFlow

## Milestone Overview

| Milestone | Focus | Dependencies | Estimated Effort |
|---|---|---|---|
| M0 | Repository foundation and local environment | None | 1 sprint |
| M1 | Event-ingestion vertical slice | M0 | 1 sprint |
| M2 | Event consumer and durable storage | M0, M1 | 1 sprint |
| M3 | Popularity ranking baseline | M2 | 1 sprint |
| M4 | Redis caching and online features | M2, M3 | 1 sprint |
| M5 | Offline evaluation pipeline | M3 | 1 sprint |
| M6 | Additional recommendation models | M5 | 2 sprints |
| M7 | Model versioning and shadow evaluation ✅ | M6 | 1 sprint |
| M8 | Resilience and dead-letter handling ✅ | M2 | 1 sprint |
| M9 | Load testing and database optimization ✅ | M0–M8 | 1 sprint |
| M10 | Monitoring dashboard and portfolio docs ✅ | M0–M9 | 1 sprint |

## Detailed Milestones

### M0: Repository Foundation

**Scope:** Project scaffolding, Docker Compose, tooling configuration.

**Deliverables:**
- Root README with setup commands
- Docker Compose (PostgreSQL, Redis, Redpanda)
- .NET solution with ASP.NET Core project
- Python project with FastAPI
- Makefile for common commands
- GitHub Actions CI configuration

**Acceptance Criteria:**
- `docker compose up` starts all infrastructure containers.
- `make build` builds both .NET and Python projects.
- `make test` runs unit tests for both platforms.
- `make lint` runs formatting and linting for both platforms.

### M1: Event-Ingestion Vertical Slice

**Scope:** One end-to-end event flow: HTTP → Kafka → Consumer → PostgreSQL.

**Deliverables:**
- Event ingestion API (C#) with validation and idempotency
- Event consumer (Python) that persists to PostgreSQL
- Integration tests for the event flow
- Structured logging and metrics

**Acceptance Criteria:**
- `curl -X POST localhost:5000/api/v1/events` returns 202.
- Duplicate event IDs return 409 Conflict.
- Events appear in PostgreSQL `raw_events` table.
- Consumer produces structured logs.
- Integration tests pass.

### M2: Event Consumer and Durable Storage

**Scope:** Robust consumer with retry, dead-letter, and offset management.

**Deliverables:**
- Configurable retry policy
- Dead-letter queue
- Consumer offset tracking
- PostgreSQL indexes and query optimization

### M3: Popularity Ranking Baseline

**Scope:** Simple popularity-based recommendation model.

**Deliverables:**
- Feature pipeline: compute view/favorite/purchase counts
- Popularity scoring function
- Ranking API: returns top-K popular items

### M4: Redis Caching and Online Features

**Scope:** Cache recommendation results and user/item features in Redis.

**Deliverables:**
- Cache-aside pattern for recommendations
- Cache with configurable TTL
- Graceful degradation when Redis is unavailable
- Cache hit rate metrics

### M5: Offline Evaluation Pipeline

**Scope:** Reproducible model evaluation with standard metrics.

**Deliverables:**
- Train/test split (temporal)
- Precision@K, Recall@K, NDCG@K computation
- Evaluation report generation
- Baseline comparison (random vs popularity)

### M6: Additional Recommendation Models

**Scope:** Logistic regression, GBDT, collaborative filtering.

**Deliverables:**
- Feature engineering pipeline
- Logistic regression model
- Gradient boosting model (XGBoost/LightGBM)
- Collaborative filtering model
- Model comparison report

### M7: Model Versioning and Shadow Evaluation ✅

**Scope:** Track model versions, compare models side-by-side.

**Deliverables:**
- Model registry in PostgreSQL (models + model_versions tables)
- Model version tags with `is_active` flag for version pinning
- Shadow deployment: serve multiple models to a fraction of traffic (configurable via `traffic_fraction`)
- A/B evaluation metrics endpoint (`/api/v1/evaluation/metrics`, `/api/v1/evaluation/comparisons`)
- Model activation endpoint (`POST /api/v1/models/{name}/versions/{tag}/activate`)
- Persistent comparison storage (`shadow_comparison_results` table)
- In-memory ring buffer of recent comparisons for low-latency queries
- Prometheus counters for shadow divergence, request count, and latency
- 29 new unit tests for registry client, shadow evaluator, and M7 endpoints

### M8: Resilience and Dead-Letter Handling ✅

**Scope:** Circuit breakers, graceful degradation, comprehensive error handling.

**Deliverables:**
- Circuit breaker for Redis and PostgreSQL (Closed → Open → Half-Open, configurable thresholds and recovery timeouts)
- Circuit breaker wrappers in PopularityService for all Redis cache operations and DB queries
- Statement timeouts on all PostgreSQL connections (5s ranking-api, 10s consumer/pipeline, 30s model-training)
- Dead-letter reprocessing script (`scripts/reprocess_dead_letter.py`) with dry-run mode and Kafka re-publish
- Redis socket timeouts (connect=2s, operation=2s)
- 11 new circuit breaker unit tests (state transitions, fallback, half-open recovery, reset)
- 5 new dead-letter reprocess unit tests

### M9: Load Testing and Database Optimization ✅

**Scope:** Performance benchmarks and database tuning.

**Deliverables:**
- k6 load test scripts for ingestion (`load-tests/ingestion-test.js`) and ranking (`load-tests/recommendation-test.js`) APIs with staged ramp-up, threshold assertions, and custom metrics
- Composite indexes `(user_id, occurred_at)`, `(item_id, occurred_at)`, `(failed_at)`, `(error_type)` for query performance
- Makefile targets: `load-test-ingestion`, `load-test-ranking`, `db-analyze-queries`, `db-index-sizes`, `db-unused-indexes`
- Benchmark report template at `benchmarks/README.md` with YAML template and before/after comparison tables
- Realistic synthetic event payloads with random UUIDs, item/user/session IDs, and vehicle metadata

### M10: Monitoring Dashboard and Portfolio Documentation

**Scope:** Grafana dashboard, comprehensive README, portfolio-ready presentation.

**Deliverables:**
- Grafana dashboard with key metrics — `infra/monitoring/grafana/dashboards/rankflow-overview.json`
- Prometheus alerting rules — `infra/monitoring/prometheus/alerts.yml`
- Prometheus scrape config — `infra/monitoring/prometheus/prometheus.yml`
- Grafana auto-provisioning — datasources + dashboard provider in `infra/monitoring/grafana/`
- Docker Compose — Prometheus + Grafana services added to `docker-compose.yml`
- Architecture decision log review — all 7 ADRs finalized
- README with architecture diagrams — updated with Prometheus/Grafana data flow
- Demo script — `scripts/demo.sh` with `--ingestion`, `--ranking`, `--quick` modes
- Video recording guide — `docs/demo-guide.md` with scenarios and narration scripts
