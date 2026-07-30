# ADR-005: C# and Python Service Boundaries

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

RankFlow uses both C# (.NET) and Python services. Clear boundaries prevent coupling, redundant implementations, and confusion about which language to use for what.

## Decision

### Language Boundaries

| Domain | Language | Rationale |
|---|---|---|
| Event ingestion API | C# | Strong typing, performance, ASP.NET Core maturity |
| Event consumer | Python | Kafka ecosystem, simpler for stream processing |
| Feature pipeline | Python | ML/numPy/pandas ecosystem |
| Model training | Python | scikit-learn, ML libraries |
| Ranking API | Python | Same ecosystem as training, no serialization gap |
| Dashboard | Python (FastAPI) | Consistent with ranking API |

### Communication Boundaries

| Between | Protocol | Contract |
|---|---|---|
| Client → Ingestion API | HTTP/JSON | OpenAPI schema |
| Ingestion API → Redpanda | Kafka protocol | Protobuf |
| Redpanda → Consumer | Kafka protocol | Protobuf |
| Consumer → PostgreSQL | SQL | Relational schema |
| Model Training → Model Registry | Filesystem + DB | Pickle/ONNX + metadata |
| Ranking API → Redis | Redis protocol | Serialized JSON |
| Client → Ranking API | HTTP/JSON | OpenAPI schema |

### No Direct Communication

- C# services never call Python services directly (and vice versa).
- All cross-service communication happens through Kafka or the database.
- This avoids tight coupling between services.

## Rationale

1. **C# for ingestion** — ASP.NET Core is mature, performant, and provides strong validation (FluentValidation).
2. **Python for ML** — The ML ecosystem (scikit-learn, NumPy, pandas) is unmatched in Python.
3. **Kafka as integration layer** — Decouples services; each can be deployed independently.
4. **Shared schema** — Protobuf schemas in `packages/contracts/proto/` ensure type safety across languages.

## Consequences

- Developers need both .NET and Python tooling installed.
- Schema changes must be propagated to both C# and Python codegen.
- Kafka message format becomes a compatibility contract.

## Compliance

C# services: `apps/ingestion-api/`, `packages/shared-dotnet/`
Python services: `services/event-consumer/`, `services/feature-pipeline/`, `services/model-training/`, `apps/ranking-api/`
