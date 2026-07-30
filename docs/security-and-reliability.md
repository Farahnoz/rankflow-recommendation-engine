# Security and Reliability — RankFlow

## 1. Security Principles

1. **Secrets never in source code.** All secrets (passwords, API keys, tokens) are loaded from environment variables or secret stores.
2. **Defense in depth.** Multiple layers of validation, rate limiting, and error handling.
3. **Least privilege.** Each service has minimal required access.
4. **Input validation.** All external input is validated at the boundary.

## 2. Authentication and Authorization

### 2.1 Development Environment

- No authentication required for local development.
- API keys can be configured for production deployment.
- Rate limiting applied per client IP.

### 2.2 API Key Authentication (Future)

- API keys stored as hashed values in database.
- Key rotation supported.
- Keys are scoped to specific event sources.

## 3. Rate Limiting

### 3.1 Ingestion API

- Default: 1000 requests/second per client IP.
- Implemented via Redis counter with sliding window.
- Returns `429 Too Many Requests` with `Retry-After` header.

### 3.2 Ranking API

- Default: 500 requests/second per client IP.
- Cached responses reduce actual database load.

## 4. Reliability Patterns

### 4.1 Circuit Breaker (M8)

The ranking API implements circuit breakers for Redis and PostgreSQL. The implementation
is in `apps/ranking-api/src/circuit_breaker.py` and uses three states:

| Dependency | Failure Threshold | Recovery Timeout | Half-Open Max Requests |
|---|---|---|---|
| Redis | 3 failures | 15s | 2 |
| PostgreSQL | 5 failures | 30s | 3 |

- **Closed**: Normal operation. Failures are counted; success resets the counter.
- **Open**: After N consecutive failures, fail fast. Falls back to cached/default data.
- **Half-Open**: After recovery timeout, allows limited probe requests. Success → Closed, Failure → Open.

All Redis calls in `PopularityService` are wrapped via `call_with_circuit_breaker()`:
cache reads fall back to cache-miss (→ DB query), cache writes are silently skipped.
PostgreSQL queries fall back to empty results or cached data.

### 4.2 Statement Timeouts (M8)

All PostgreSQL connections have statement timeouts:

| Service | Timeout | Reason |
|---|---|---|
| ranking-api | 5s | Per-request queries, must be fast |
| event-consumer | 10s | Batch/retry context |
| feature-pipeline | 10s | Batch context |
| model-training | 30s | Long-running training queries |

Plus Redis socket timeouts: connect=2s, operation=2s.

### 4.3 Retry Policy

| Operation | Max Retries | Backoff | Notes |
|---|---|---|---|
| Kafka produce | 3 | Exponential (100ms, 500ms, 2s) | Idempotent producer |
| Consumer processing | 3 | Exponential + jitter (1s base, 30s max) | Configurable, dead-letter on exhaustion |
| Redis get/set | 2 | Linear (50ms, 100ms) | Fallback to DB on failure |
| PostgreSQL write | 2 | Exponential (100ms, 500ms) | Unique constraint handles duplicates |

### 4.4 Graceful Degradation

| Failure | Behavior |
|---|---|
| Redis unavailable | Bypass cache, read from PostgreSQL, log warning |
| Redis circuit open | Same as unavailable — cache miss → DB query |
| PostgreSQL unavailable | Accept events to Kafka, queue for later persistence |
| PostgreSQL circuit open | Return empty/cached results, log warning |
| Kafka unavailable | Return 503, client retries |
| Ranking model unavailable | Fall back to popularity baseline |
| Shadow model fails | Skip evaluation, continue with primary |
| Feature pipeline offline | Serve stale cached recommendations |

## 5. Dead-Letter Handling

Events that cannot be processed after all retries are sent to a dead-letter topic.
Three error categories are distinguished:

1. **JSONDecodeError** (unprocessable payload) → dead-letter immediately, retry_count=0
2. **KeyError** (missing required fields) → dead-letter immediately, retry_count=0
3. **Transient errors** (DB timeout, connection error) → retry 3x with exponential backoff, then dead-letter with retry_count=3

```sql
-- Dead-letter table in PostgreSQL
CREATE TABLE dead_letter_events (
    id              BIGSERIAL PRIMARY KEY,
    event_id        UUID NOT NULL,
    original_topic  VARCHAR(128) NOT NULL,
    original_offset BIGINT NOT NULL,
    error_message   TEXT,
    error_type      VARCHAR(128),
    raw_payload     JSONB NOT NULL,
    failed_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    retry_count     INTEGER NOT NULL DEFAULT 0
);
```

### 5.1 Dead-Letter Reprocessing (M8)

The script `scripts/reprocess_dead_letter.py` reads failed events from `dead_letter_events`
and re-publishes them to the main Kafka topic:

```bash
# Dry-run: list dead letters without publishing
python scripts/reprocess_dead_letter.py --dry-run --limit 50

# Reprocess up to 100 dead letters and delete on success
python scripts/reprocess_dead_letter.py --limit 100 --delete-after

# Default: reprocess 100 without deleting
python scripts/reprocess_dead_letter.py
```

The script:
- Reads oldest dead-letter events first (ORDER BY failed_at ASC)
- Re-publishes each event's raw_payload to the original Kafka topic
- Optionally deletes successful entries
- Logs progress and summary

## 6. Data Durability

- Events are acknowledged to the client only after being produced to Kafka (not after DB write).
- Kafka topic `rankflow.events.v1` uses `acks=all` for production (dev can use `acks=1`).
- Consumer commits offset only after successful PostgreSQL write.
- Database backups: PostgreSQL WAL archiving (production).

## 7. Monitoring Alerts (Future)

| Alert Condition | Severity | Action |
|---|---|---|
| Error rate > 1% | Critical | Pager |
| P99 latency > 1s | Critical | Pager |
| Cache hit rate < 40% | Warning | Investigate |
| Consumer lag > 10000 | Warning | Scale consumers |
| Disk usage > 80% | Warning | Cleanup old data |
