# Benchmark Strategy — RankFlow

## 1. Principles

1. **All benchmarks must be reproducible.** Every reported result must include hardware, OS, dataset, command, and configuration.
2. **Do not fake results.** Never claim performance that isn't measured.
3. **Benchmark in the target environment.** Docker Compose local benchmarks are valid but must be labeled as such.
4. **Report negative results.** If an optimization doesn't help, say so.

## 2. Performance Benchmarks

### 2.1 Event Ingestion Throughput

| Metric | Tool | Target | Measured | Status |
|---|---|---|---|---|
| Requests/sec | k6 | > 1000 req/s | **1,742 req/s** | ✅ |
| P50 latency | k6 | < 50ms | **10.56 ms** | ✅ |
| P95 latency | k6 | < 150ms | **15.82 ms** | ✅ |
| P99 latency | k6 | < 300ms | **26.17 ms** | ✅ |
| Error rate | k6 | < 0.1% | **0.00%** | ✅ |

**Command:**
```bash
INGESTION_URL="http://localhost:5001" k6 run load-tests/ingestion-test.js \
  --vus 20 \
  --duration 60s \
  --out json=benchmarks/ingestion-results.json
```

### 2.2 Recommendation API Latency

| Metric | Tool | Target | Measured | Status |
|---|---|---|---|---|
| Requests/sec (total) | k6 | > 500 req/s | **2,527 req/s** | ✅ |
| Popular P50 latency | k6 | < 50ms | **5 ms** | ✅ |
| Popular P95 latency | k6 | < 200ms | **8 ms** | ✅ |
| Popular P99 latency | k6 | < 500ms | **23 ms** | ✅ |
| Error rate | k6 | < 0.1% | **0.00%** | ✅ |
| Feature P50 latency | k6 | — | **15 ms** | — |
| Feature P95 latency | k6 | — | **127 ms** | — |

**Command:**
```bash
RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js \
  --vus 50 \
  --duration 60s
```

**Environment:** Native PostgreSQL (Postgres.app, port 5432) + native Redis (brew, port 6379)
— Docker Desktop was unstable on macOS during extended runs.

### 2.3 Database Query Performance

| Query | Planning Time | Execution Time | Index Used | Rows Scanned |
|---|---|---|---|---|
| User feature (user_id + 30d) | 1.497 ms | **0.073 ms** | `idx_raw_events_user_id` | 0 (no matching user) |
| Popularity score (7d window) | 0.990 ms | **22.566 ms** | `idx_raw_events_occurred_at` | 23,265 |
| Item features (item_id lookup) | — | sub-ms | `item_features_pkey` | 1 |

Database query analysis can be run via `make db-analyze-queries` against
native PostgreSQL (Docker Compose must be running for the Makefile target).

## 3. Model Evaluation Benchmarks

### 3.1 Offline Metrics

| Metric | Popularity | Logistic Regression | Collaborative Filtering |
|---|---|---|---|
| Precision@5 | TBD | TBD | TBD |
| Recall@5 | TBD | TBD | TBD |
| NDCG@5 | TBD | TBD | TBD |
| Precision@10 | TBD | TBD | TBD |
| Recall@10 | TBD | TBD | TBD |
| NDCG@10 | TBD | TBD | TBD |

### 3.2 Training Performance

| Model | Dataset Size | Training Time | Memory Usage |
|---|---|---|---|
| Popularity | N/A | N/A | N/A |
| Logistic Regression | TBD | TBD | TBD |
| Collaborative Filtering | TBD | TBD | TBD |

## 4. Benchmark Results

See [`benchmarks/README.md`](../benchmarks/README.md) for the latest published
results. The template below documents the environment setup for reproducibility.

```yaml
date: 2026-07-29
hardware:
  cpu: Apple M4 Pro (14 cores)
  ram: 48 GB
  disk: SSD
os: macOS 15.2
execution: Docker Compose / Native
dataset:
  name: synthetic_vehicle_events
  events: 100000
  users: 10000
  items: 5000
  native_pg_connection: postgresql://postgres@localhost:5432/rankflow
concurrency:
  ingestion_vus: 20
  ingestion_duration: 60s
  recommendation_vus: 50
  recommendation_duration: 60s
commands:
  ingestion: k6 run load-tests/ingestion-test.js --vus 20 --duration 60s
  recommendation: k6 run load-tests/recommendation-test.js --vus 50 --duration 60s
configuration:
  redis_ttl_seconds: 300
  cache_enabled: true
  rate_limit: 100/s
results:
  ingestion_rps: 1742
  ingestion_p50_ms: 10.56
  ingestion_p95_ms: 15.82
  ingestion_p99_ms: 26.17
  ingestion_error_rate: 0.00
  recommendation_rps: 2527
  recommendation_popular_p50_ms: 5
  recommendation_popular_p95_ms: 8
  recommendation_popular_p99_ms: 23
  recommendation_feature_p50_ms: 15
  recommendation_feature_p95_ms: 127
  recommendation_error_rate: 0.00
  db_user_query_ms: 0.073
  db_popularity_query_ms: 22.566
  cache_hit_rate: TBD
  cpu_usage_percent: TBD
  memory_usage_mb: TBD
```

## 5. Benchmark Scripts

Located in `load-tests/`:

| Script | Target | Tool |
|---|---|---|
| `ingestion-test.js` | Ingestion API | k6 (staged ramp-up: 20 → 50 → 0 VUs) |
| `recommendation-test.js` | Ranking API | k6 (staged ramp-up: 20 → 100 → 0 VUs) |

Run with:

```bash
make load-test-ingestion      # 20 VUs, 60s
make load-test-ingestion-staged  # staged ramp-up to 50 VUs, 120s
make load-test-ranking         # 50 VUs, 60s
make load-test-ranking-staged  # staged ramp-up to 100 VUs, 120s
make load-test-all             # both sequentially
```

Results are output to `benchmarks/` as JSON files. Use `benchmarks/README.md`
as the template for reporting results.

### Prerequisites

Install [k6](https://k6.io/):
```bash
brew install k6
```

The ingestion API and ranking API must be running (via Docker Compose or natively).
