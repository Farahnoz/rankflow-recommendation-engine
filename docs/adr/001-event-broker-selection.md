# ADR-001: Event Broker Selection

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

RankFlow needs a durable event broker to decouple event ingestion from event processing. Requirements include:
- At-least-once delivery semantics
- Durable persistence
- Consumer offset management
- Multiple consumer groups
- Configurable retention

## Options Considered

| Option | Pros | Cons |
|---|---|---|
| **Redpanda** | Single binary (no ZooKeeper), Kafka-compatible, fast, Docker-friendly | Smaller community than Apache Kafka |
| **Apache Kafka** | Mature, widely adopted, extensive tooling | Requires ZooKeeper/KRaft, heavier resource usage |
| **RabbitMQ** | Simple setup, good for task queues | Not optimized for event streaming, limited replay |
| **NATS** | Lightweight, fast | Limited persistence, smaller ecosystem |

## Decision

Use **Redpanda** as the event broker.

## Rationale

1. **Kafka-compatible** — Uses the Kafka protocol, so standard Kafka clients work.
2. **No ZooKeeper dependency** — Single binary simplifies Docker Compose setup.
3. **Performance** — Benchmarks show lower latency than Kafka for equivalent throughput.
4. **Docker-friendly** — Small container image, fast startup.
5. **Sufficient for development** — The broker runs locally; no cloud dependency.

## Consequences

- All services use standard Kafka client libraries (Confluent .NET, confluent-kafka-python).
- Can migrate to Apache Kafka later by changing connection strings.
- Limited to Redpanda-specific features (not used initially).

## Compliance

Redpanda topics: `rankflow.events.v1`, `rankflow.events.dead-letter`
