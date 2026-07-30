# ADR-003: Event Idempotency Strategy

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

Events can be submitted multiple times (client retries, network issues). The system must handle duplicates deterministically to maintain data integrity.

## Options Considered

| Option | Pros | Cons |
|---|---|---|
| **Composite unique constraint** (event_id + source) | Simple, durable, no race conditions | Requires DB write to detect duplicate |
| **Redis dedup set** | Fast check before DB write | Data loss if Redis is flushed, complex consistency |
| **Kafka idempotent producer** | Kafka-level dedup | Only for same-producer retries, not cross-client |
| **Application-level dedup table** | Explicit, auditable | Additional table |

## Decision

Use a **composite primary key** (event_id, source) in the `event_deduplication` table, enforced by a UNIQUE constraint, with application-level duplicate detection.

### How it works

1. Consumer checks `event_deduplication` table for existing (event_id, source).
2. If exists: skip processing, log duplicate, commit offset.
3. If not exists: INSERT into `raw_events` and `event_deduplication` in a transaction.
4. Ingestion API also checks idempotency before publishing to Kafka (Redis-based check for fast rejection).

### Dual-layer approach

| Layer | Mechanism | Purpose |
|---|---|---|
| **Ingestion API** (in-memory + Redis) | Bloom filter / Redis SET with TTL | Quick rejection of obvious duplicates |
| **Consumer** (PostgreSQL) | UNIQUE constraint on (event_id, source) | Final guarantee against duplicates |

## Rationale

1. **PostgreSQL UNIQUE constraint** guarantees no duplicate processing even with concurrent consumers.
2. **Redis layer** reduces load on PostgreSQL from obvious duplicate submissions.
3. No distributed transaction needed — each layer is independent.

## Limitations

- PostgreSQL unique constraint means one consumer must fail on duplicate INSERT (handled by catching the exception).
- Redis TTL means very old duplicates won't be caught by the API layer (consumer still catches them).
- In distributed deployment with multiple API instances, Redis provides shared dedup state.

## Compliance

Tables: `event_deduplication(event_id, source)` with PRIMARY KEY constraint.
