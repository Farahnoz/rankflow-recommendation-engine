# Query Optimization — RankFlow

## 1. Current Indexes

### raw_events

| Index | Columns | Type | Purpose |
|---|---|---|---|
| `raw_events_pkey` | `event_id` | PRIMARY KEY (btree) | Unique event lookup |
| `idx_raw_events_event_type` | `event_type` | btree | Filter by event type |
| `idx_raw_events_user_id` | `user_id` | btree | Find events by user (feature computation) |
| `idx_raw_events_item_id` | `item_id` | btree | Find events by item (feature computation) |
| `idx_raw_events_occurred_at` | `occurred_at` | btree | Time-range queries and TTL deletion |

### event_deduplication

| Index | Columns | Type | Purpose |
|---|---|---|---|
| `event_deduplication_pkey` | `(event_id, source)` | PRIMARY KEY (btree) | Idempotency check |

### user_features / item_features

| Index | Columns | Type | Purpose |
|---|---|---|---|
| `user_features_pkey` | `user_id` | PRIMARY KEY (btree) | User lookup |
| `item_features_pkey` | `item_id` | PRIMARY KEY (btree) | Item lookup |

### dead_letter_events

| Index | Columns | Type | Purpose |
|---|---|---|---|
| `dead_letter_events_pkey` | `id` | PRIMARY KEY (btree) | Unique DLQ entry |
| (recommended) | `(failed_at)` | btree | Time-based DLQ cleanup |
| (recommended) | `(error_type)` | btree | Error-type grouping for alerts |

### consumer_offsets

| Index | Columns | Type | Purpose |
|---|---|---|---|
| `consumer_offsets_pkey` | `partition` | PRIMARY KEY (btree) | Offset by partition |
| `idx_consumer_offsets_group` | `(topic, group_id)` | btree | Offset recovery by consumer group |

## 2. Query Analysis

### 2.1 Event Ingestion (INSERT)

```sql
-- High-frequency INSERT by event_id
INSERT INTO raw_events (...) VALUES (...) ON CONFLICT DO NOTHING;
-- The PK index handles this efficiently.
-- Estimated cost: O(log n) per insert.
```

### 2.2 User Feature Computation

```sql
-- Most common query: aggregate events by user
EXPLAIN ANALYZE
SELECT user_id, event_type, COUNT(*) as cnt
FROM raw_events
WHERE user_id = 'usr_2a3b4c5d'
  AND occurred_at >= NOW() - INTERVAL '30 days'
GROUP BY user_id, event_type;
```

**Index usage:** `idx_raw_events_user_id` + `idx_raw_events_occurred_at`
**Plan:** Index Scan on `idx_raw_events_user_id`, then filter by date.
**Optimization:** A composite index `(user_id, occurred_at)` would improve this query.

### 2.3 Item Popularity Score

```sql
-- Compute popularity for all items
EXPLAIN ANALYZE
SELECT item_id,
  SUM(CASE WHEN event_type = 'purchase' THEN 10
           WHEN event_type = 'favorite' THEN 3
           WHEN event_type = 'item_view' THEN 1
           ELSE 0 END) as score
FROM raw_events
WHERE occurred_at >= NOW() - INTERVAL '7 days'
GROUP BY item_id
ORDER BY score DESC
LIMIT 100;
```

**Index usage:** `idx_raw_events_occurred_at`
**Optimization:** A composite index `(occurred_at, event_type, item_id)` covering the query.

### 2.4 Duplicate Detection

```sql
-- Fast PK lookup
EXPLAIN ANALYZE
SELECT 1 FROM event_deduplication
WHERE event_id = '...' AND source = '...';
```

**Index usage:** Primary key index. Always instant.
**Estimated cost:** O(log n)

### 2.5 Dead-Letter Review

```sql
-- Finding unprocessed dead letters
EXPLAIN ANALYZE
SELECT * FROM dead_letter_events
WHERE failed_at >= NOW() - INTERVAL '24 hours'
ORDER BY failed_at DESC;
```

**Index usage:** Sequential scan without index.
**Recommendation:** Add `CREATE INDEX ON dead_letter_events(failed_at);`

## 3. Recommended Additional Indexes

```sql
-- M2: Composite indexes for feature computation
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_raw_events_user_occurred
  ON raw_events(user_id, occurred_at);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_raw_events_item_occurred
  ON raw_events(item_id, occurred_at);

-- M2: Dead-letter cleanup
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_dead_letter_failed_at
  ON dead_letter_events(failed_at);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_dead_letter_error_type
  ON dead_letter_events(error_type);
```

## 4. Indexing Strategy

| Index | Added In | Rationale |
|---|---|---|
| Primary keys | M0 | Required by schema |
| `event_type`, `user_id`, `item_id`, `occurred_at` | M0 | Common query filters |
| `user_id, occurred_at` composite | M9 | Feature pipeline optimization |
| `item_id, occurred_at` composite | M9 | Popularity score optimization |
| `failed_at` on dead_letter_events | M9 | DLQ monitoring |
| `error_type` on dead_letter_events | M9 | Error-type grouping for alerts |
| `recommendations` indexes | M4 | Cache lookup optimization |

## 5. Benchmark Commands

```bash
# Capture query plan
docker compose exec postgres psql -U postgres -d rankflow -c "EXPLAIN (ANALYZE, BUFFERS) <query>;"

# Index size
docker compose exec postgres psql -U postgres -d rankflow -c "
SELECT relname, relpages, reltuples, pg_size_pretty(pg_total_relation_size(relid))
FROM pg_catalog.pg_statio_user_tables
WHERE relname IN ('raw_events', 'event_deduplication', 'dead_letter_events')
ORDER BY relname;
"

# Unused indexes
docker compose exec postgres psql -U postgres -d rankflow -c "
SELECT schemaname, tablename, indexname, idx_scan
FROM pg_catalog.pg_stat_user_indexes
WHERE idx_scan = 0 AND indexname NOT LIKE '%_pkey'
ORDER BY tablename;
"
```

## 6. Performance Targets

| Query | Target Time | Current Best | Index Needed |
|---|---|---|---|
| Event by user_id (30d) | < 10ms | TBD | `(user_id, occurred_at)` |
| Popularity score (7d) | < 50ms | TBD | `(occurred_at, event_type, item_id)` |
| Duplicate check | < 1ms | PK lookup | None |
| Dead-letter review | < 20ms | TBD | `(failed_at)` |
