# ADR-007: Observability Approach

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

RankFlow must provide observability across all services for debugging, performance analysis, and monitoring. Different services are in different languages (C#, Python), requiring a unified approach.

## Decision

### Three Pillars

| Pillar | Technology | C# Library | Python Library |
|---|---|---|---|
| **Logging** | Structured JSON (Pino-style) | Serilog | structlog |
| **Metrics** | Prometheus | OpenTelemetry metrics | prometheus-client |
| **Tracing** | OpenTelemetry | OpenTelemetry SDK | OpenTelemetry SDK |

### Logging Conventions

Every log entry includes:

```json
{
  "timestamp": "2026-07-29T12:00:00.000Z",
  "level": "info",
  "service": "ingestion-api",
  "message": "Event published",
  "correlation_id": "corr_f1e2d3c4",
  "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
  "duration_ms": 12.5,
  "error": null
}
```

### Metrics

| Metric Name | Type | Description | Service |
|---|---|---|---|
| `events_received_total` | Counter | Total events received | Ingestion API |
| `events_accepted_total` | Counter | Valid events accepted | Ingestion API |
| `events_rejected_total` | Counter | Invalid events rejected | Ingestion API |
| `events_duplicate_total` | Counter | Duplicate events detected | Ingestion API |
| `events_published_total` | Counter | Events published to Kafka | Ingestion API |
| `kafka_produce_duration_ms` | Histogram | Kafka produce latency | Ingestion API |
| `events_consumed_total` | Counter | Events consumed from Kafka | Event Consumer |
| `events_persisted_total` | Counter | Events written to PostgreSQL | Event Consumer |
| `consumer_lag` | Gauge | Kafka consumer lag | Event Consumer |
| `cache_hit_total` | Counter | Cache hit count | Ranking API |
| `cache_miss_total` | Counter | Cache miss count | Ranking API |
| `recommendation_duration_ms` | Histogram | Recommendation latency | Ranking API |
| `http_requests_total` | Counter | HTTP requests by status | All |

### Health and Readiness

| Endpoint | Service | Purpose |
|---|---|---|
| `GET /health` | All | Liveness probe (is process alive?) |
| `GET /ready` | All | Readiness probe (can process requests?) |

Readiness checks:
- Ingestion API: Kafka connection
- Event Consumer: Kafka + PostgreSQL connection
- Ranking API: Redis + PostgreSQL connection

### OpenTelemetry Configuration

- OTLP exporter configured via environment variables.
- Traces sampled at 10% (configurable) for development.
- `service.name` attribute set to the service name.
- Correlation ID propagated via baggage.

## Rationale

1. **Structured logging** enables log aggregation and querying (no grep parsing).
2. **OpenTelemetry** is the industry standard for traces and metrics.
3. **Prometheus** is portable and widely supported in the monitoring ecosystem.
4. Same correlation_id across services enables end-to-end tracing.

## Consequences

- OpenTelemetry collector not configured for M0/M1 (traces export to console).
- Grafana dashboards deferred to M10.
- Standardized log format across C# and Python requires discipline.

## Compliance

All services implement `/health` and `/ready` endpoints.
All services write structured JSON logs.
All services export Prometheus metrics.
