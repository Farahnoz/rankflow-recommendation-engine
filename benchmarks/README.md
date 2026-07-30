# Benchmark Results — RankFlow

## Test Environment

**Date:** 2026-07-29
**Hardware:** Apple M4 Pro (14 cores), 48 GB RAM, SSD
**OS:** macOS 15.2 (Sequoia)
**Execution:** Docker Compose (PostgreSQL 17, Redis 7, Redpanda 24.2) + native (k6, ranking API)

## How to Run Benchmarks

1. **Install k6**: `brew install k6`
2. **Start infrastructure**: `make up`
3. **Build services**: `docker compose build`
4. **Run ingestion test**: `make load-test-ingestion`
5. **Run ranking test**: `make load-test-ranking`
6. **Run database analysis**: `make db-analyze-queries`

## Ingestion API — POST /api/v1/events

| Metric | Target | Measured | Status |
|--------|--------|----------|--------|
| Throughput | > 1,000 req/s | **1,742 req/s** | ✅ Pass |
| P50 latency | < 50 ms | **10.56 ms** | ✅ Pass |
| P95 latency | < 150 ms | **15.82 ms** | ✅ Pass |
| P99 latency | < 300 ms | **26.17 ms** | ✅ Pass |
| Error rate | < 0.1% | **0.00%** | ✅ Pass |

**Command:**
```bash
INGESTION_URL="http://localhost:5001" k6 run load-tests/ingestion-test.js --vus 20 --duration 60s
```

**Configuration:**
- 20 concurrent VUs, 60s duration (no staged ramp-up)
- Full event lifecycle: HTTP POST → Kafka → Event Consumer → PostgreSQL persist
- Redis idempotency cache enabled (24h TTL)
- Validator active (8 event types, UUID validation, timestamp bounds)

## Recommendation API — GET /api/v1/popular + GET /api/v1/item-features/{id}

| Metric | Target | Measured | Status |
|--------|--------|----------|--------|
| Throughput (total) | > 500 req/s | **2,527 req/s** | ✅ Pass |
| Popular P50 latency | < 50 ms | **5 ms** | ✅ Pass |
| Popular P95 latency | < 200 ms | **8 ms** | ✅ Pass |
| Popular P99 latency | < 500 ms | **23 ms** | ✅ Pass |
| Feature P50 latency | — | **15 ms** | — |
| Feature P95 latency | — | **127 ms** | — |
| Error rate | < 0.1% | **0.00%** | ✅ Pass |

**Command:**
```bash
RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js --vus 50 --duration 60s
```

**Configuration:**
- 50 concurrent VUs, 60s flat load
- Native PostgreSQL (Postgres.app, port 5432) + native Redis (brew, port 6379)
- 100,000 raw_events, 5,000 item_features in DB
- Redis caching enabled (300s TTL for popular items)
- Each iteration: 1x `GET /api/v1/popular` + 1x `GET /api/v1/item-features/{id}`

## Database Query Analysis

After adding composite indexes (`make up` recreates the schema), run
`make db-analyze-queries` and record the `EXPLAIN ANALYZE` output below.

### Query: User feature computation (30-day window)

| Metric | After Indexing |
|--------|----------------|
| Planning Time | 1.497 ms |
| Execution Time | 0.073 ms |
| Index Used | `idx_raw_events_user_id` |
| Scan Type | Bitmap Index Scan → Bitmap Heap Scan → Sort → GroupAggregate |
| Buffers | 5 (shared hit) |

### Query: Item popularity score (7-day window)

| Metric | After Indexing |
|--------|----------------|
| Planning Time | 0.990 ms |
| Execution Time | 22.566 ms |
| Index Used | `idx_raw_events_occurred_at` |
| Scan Type | Bitmap Index Scan → Bitmap Heap Scan (23,265 rows) → HashAggregate → Top-N Sort |
| Buffers | 2,786 (shared hit) |

### Query: Dead-letter review (24-hour window)

`dead_letter_events` table not present in native PostgreSQL (no dead-letter events recorded during ingestion).

### Table Sizes

| Table | Rows | Size |
|-------|------|------|
| `raw_events` | 100,000 | 79 MB |
| `item_features` | 5,000 | 1,048 kB |
| `user_features` | 10,000 | 2,664 kB |
| `event_deduplication` | 0 | 8,192 bytes |

## Summary

- **Ingestion API**: All targets met (1,742 req/s, 10.56 ms P50, 0% errors)
- **Recommendation API**: All targets met (2,527 req/s, 5 ms P50 popular, 0% errors)
- **Database indexes**: Active and performing well — user queries in < 1 ms, popularity aggregation in ~23 ms
- **Table sizes**: raw_events at 79 MB (100k rows), item_features at 1 MB (5k rows)
