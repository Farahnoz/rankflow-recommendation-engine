# ADR-004: Redis Caching Strategy

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

RankFlow uses Redis for three purposes: caching recommendations, storing online feature vectors, and rate limiting. Each use case has different consistency and availability requirements.

## Decision

Use **cache-aside (lazy loading)** as the primary caching pattern.

### Pattern: Cache-Aside (Lazy Loading)

```
Read:    Check cache -> Hit? Return. Miss? Load from DB -> Store in cache -> Return.
Write:   Write to DB -> Invalidate cache entry.
```

### Cache Configuration

| Cache | Key Pattern | TTL | Eviction | Purpose |
|---|---|---|---|---|
| Recommendations | `rec:user:{user_id}` | 300s | LRU | Reduce ranking API latency |
| User features | `feature:user:{user_id}` | 3600s | LRU | Online feature serving |
| Item features | `feature:item:{item_id}` | 3600s | LRU | Online feature serving |
| Rate limit | `ratelimit:{ip}` | 1s | No eviction | Rate limiting counters |
| Idempotency | `dedup:{event_id}` | 86400s | LRU | Fast duplicate rejection |

### Graceful Degradation

- If Redis is unavailable, skip cache and read/write directly to PostgreSQL.
- Log a warning when Redis connection fails.
- Expose `cache_hit_rate` as a Prometheus metric.

## Rationale

1. **Cache-aside** is simple to implement and debug.
2. **TTL-based invalidation** avoids cache consistency complexity.
3. **LRU eviction** ensures hot data stays cached.
4. Separate key prefixes avoid collisions between different cache types.

## Consequences

- Cache staleness is bounded by TTL (max 5 minutes for recommendations).
- Cache miss spikes after deployment / TTL expiry.
- Redis memory usage grows with unique users/items (bounded by LRU).

## Compliance

- All Redis operations wrapped in try/catch with fallback to PostgreSQL.
- Cache hit rate exposed as Prometheus counters (`rankflow_cache_hits_total`, `rankflow_cache_misses_total`, `rankflow_cache_requests_total`) at `GET /metrics` with `service` and `cache` labels.
- Online item features written to Redis hashes (`feature:item:{item_id}`) by the feature pipeline after each batch run.
