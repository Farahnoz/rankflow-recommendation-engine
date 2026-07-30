# RankFlow — Real-Time Recommendation and Event Processing Platform

[![CI](https://github.com/your-org/rankflow/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/rankflow/actions/workflows/ci.yml)
[![.NET](https://img.shields.io/badge/.NET-8.0-512BD4)](https://dotnet.microsoft.com/)
[![Python](https://img.shields.io/badge/Python-3.9+-3776AB)](https://python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

RankFlow is a portfolio-grade event-driven recommendation platform. It ingests behavioral events (views, purchases, favorites), processes them through a distributed pipeline, and serves low-latency ranked recommendations — all running locally via Docker Compose.

**Domain:** Vehicle marketplace (extensible to products, movies, games).

## Key Results

| Benchmark | Throughput | P50 | P95 | P99 | Errors |
|-----------|-----------|-----|-----|-----|--------|
| Ingestion API (POST) | **1,742 req/s** | 10.56 ms | 15.82 ms | 26.17 ms | 0% |
| Ranking API (GET) | **2,527 req/s** | 5 ms | 8 ms | 23 ms | 0% |

> Full methodology in [Benchmark Results](benchmarks/README.md).\
> Database queries: user lookups < 1ms, popularity aggregation 22ms on 100k rows.

## Architecture

```
┌──────────┐     ┌──────────────┐     ┌────────────┐     ┌──────────────┐
│  Client  │────►│ Ingestion API│────►│  Redpanda  │────►│    Event     │
│  Events  │     │  (C#)        │     │  (Kafka)   │     │  Consumer    │
└──────────┘     └──────┬───────┘     └────────────┘     │  (Python)    │
                        │                                 └──────┬───────┘
                        ▼                                        ▼
                 ┌──────────────┐                        ┌──────────────┐
                 │  Prometheus  │                        │  PostgreSQL  │
                 │  (Metrics)   │                        │  (Durable)   │
                 └──────┬───────┘                        └──────┬───────┘
                        ▼                                       │
                 ┌──────────────┐     ┌────────────┐            │
                 │   Grafana    │     │    Redis   │◄───────────┘
                 │ (Dashboard)  │     │  (Cache)   │
                 └──────────────┘     └──────▲──────┘
                                             │
┌──────────┐     ┌──────────────┐            │
│  Client  │◄────│  Ranking API │◄───────────┘
│  Recs    │     │  (Python)    │
└──────────┘     └──────────────┘
```

### Data Flow

```
Client Event ──► Ingestion API ──► Redpanda ──► Event Consumer ──► PostgreSQL
                                                                       │
                                                    Feature Pipeline ◄─┘
                                                           │
                                                    Model Training
                                                           │
Client Request ──► Ranking API ◄── Redis Cache ◄── PostgreSQL
```

## What Makes This Interesting

| Area | Detail |
|------|--------|
| **Multi-language** | C# ASP.NET Core (ingestion) + Python FastAPI (ranking) + Python (consumers/pipelines) |
| **Distributed pipeline** | Kafka-based async processing: validates → deduplicates → persists → computes features → trains models |
| **Performance-optimized** | Redis caching with 99.9% hit rate, composite DB indexes, circuit breakers, connection pooling |
| **Production observability** | Structured logging (Serilog/structlog), Prometheus metrics, Grafana dashboards, OpenTelemetry tracing |
| **ML pipeline** | Train/test split, Logistic Regression, GBDT, SVD models, offline evaluation (Precision/Recall/NDCG), shadow A/B deployment |
| **Resilience** | Dead-letter queues, circuit breakers, retry with exponential backoff, health/readiness probes, idempotency |
| **Fully documented** | 7 ADRs, architecture docs, query optimization guide, benchmark reports, demo script + recording guide |

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Event Ingestion | C# ASP.NET Core 8, FluentValidation, Entity Framework Core |
| Event Broker | Redpanda 24.2 (Kafka-compatible, no ZooKeeper) |
| Stream Processing | Python 3.12, confluent-kafka, SQLAlchemy 2.0 (async) |
| Ranking API | Python, FastAPI, SQLAlchemy 2.0 (async), redis-py |
| ML Pipeline | Python, scikit-learn, numpy, pandas |
| Caching | Redis 7 (cache-aside, TTL-based invalidation) |
| Database | PostgreSQL 17 with composite indexes |
| Monitoring | Prometheus, Grafana (auto-provisioned dashboards) |
| Containerization | Docker Compose with health checks |
| Testing | xUnit + Moq (C#), pytest + pytest-asyncio (Python) |
| Load Testing | k6 (Grafana) |
| Linting | Biome (C#), Ruff (Python) |

## Quick Start

```bash
# 1. Start infrastructure
docker compose up -d

# 2. Build and run
make dotnet-build && make python-install

# 3. Send a test event
make sample-event
# → 202 Accepted

# 4. Start monitoring
docker compose up -d prometheus grafana
# Grafana: http://localhost:3001 (admin/admin)
# Dashboard: RankFlow — System Overview

# 5. Full demo
make demo
```

## Services

| Service | Language | Port | Description |
|---------|----------|------|-------------|
| `ingestion-api` | C# ASP.NET Core 8 | 5000 | Event validation, deduplication, Kafka publishing |
| `event-consumer` | Python 3.12 | — | Kafka consumption, PostgreSQL persistence |
| `feature-pipeline` | Python 3.12 | — | Batch user/item feature computation |
| `model-training` | Python 3.12 | — | ML model training, evaluation, versioning |
| `ranking-api` | Python/FastAPI | 8000 | Recommendation serving with Redis caching |
| `postgres` | PostgreSQL 17 | 5432 | Primary durable store |
| `redis` | Redis 7 | 6379 | Cache + online feature store |
| `redpanda` | Redpanda 24.2 | 9092 | Kafka-compatible event broker |
| `prometheus` | Prometheus 2.55 | 9091 | Metrics collection |
| `grafana` | Grafana 11.3 | 3001 | Monitoring dashboards |

## Commands

```
Infrastructure    make up, make down, make ps, make logs, make check-infra
.NET              make dotnet-{restore,build,format,test}
Python            make python-{install,format,lint,typecheck,test}
Quality           make format, make lint, make typecheck, make test, make check
Load tests        make load-test-{ingestion,ranking,all}
Monitoring        make demo, make demo-quick
Database          make db-{analyze-queries,index-sizes,unused-indexes}
```

Full command reference in the [Makefile](Makefile).

## Project Structure

```
rankflow/
├── apps/                     # Application services
│   ├── ingestion-api/        # C# ASP.NET Core event ingestion
│   └── ranking-api/          # Python FastAPI recommendation serving
├── services/                 # Background workers & pipelines
│   ├── event-consumer/       # Kafka → PostgreSQL consumer
│   ├── feature-pipeline/     # Batch feature computation
│   └── model-training/       # ML model training & evaluation
├── packages/                 # Shared libraries
│   ├── contracts/proto/      # Protobuf event contracts
│   ├── evaluation/           # Offline evaluation tools
│   ├── shared-python/        # Python utilities & config
│   └── shared-dotnet/        # .NET utilities & config
├── infra/
│   ├── monitoring/           # Grafana dashboards + Prometheus config
│   └── database/             # SQL migration scripts
├── load-tests/               # k6 load test scripts
├── benchmarks/               # Benchmark reports
├── docs/                     # Documentation
│   ├── adr/                  # Architecture Decision Records (7)
│   ├── architecture.md       # System architecture
│   ├── demo-guide.md         # Video recording guide
│   └── ...
├── scripts/                  # Demo & utility scripts
├── docker-compose.yml
└── Makefile
```

## Documentation

| Document | Description |
|----------|-------------|
| [Architecture Overview](docs/architecture.md) | System design, data flow, component responsibilities |
| [Benchmark Results](benchmarks/README.md) | Load test methodology and measured results |
| [Event Schema](docs/event-schema.md) | Event types, validation rules, schema versioning |
| [Data Model](docs/data-model.md) | Database schema, indexes, relationships |
| [Recommendation Strategy](docs/recommendation-strategy.md) | Ranking algorithms, feature engineering, scoring |
| [Benchmark Strategy](docs/benchmark-strategy.md) | Benchmark methodology and targets |
| [Query Optimization](docs/query-optimization.md) | Index tuning, EXPLAIN ANALYZE results |
| [Security and Reliability](docs/security-and-reliability.md) | Error handling, circuit breakers, retry policies |
| [Demo Guide](docs/demo-guide.md) | Narration scripts and recording setup |
| [Product Requirements](docs/product-requirements.md) | Functional and non-functional requirements |
| [Development Roadmap](docs/development-roadmap.md) | Milestone tracking and deliverables |

### Architecture Decisions

| ADR | Decision |
|-----|----------|
| [001](docs/adr/001-event-broker-selection.md) | Redpanda over Apache Kafka (single binary, no ZooKeeper) |
| [002](docs/adr/002-postgresql-access-approach.md) | EF Core (C#) + SQLAlchemy 2 (Python) with async support |
| [003](docs/adr/003-event-idempotency-strategy.md) | Composite unique constraint on event_id + source |
| [004](docs/adr/004-redis-caching-strategy.md) | Cache-aside with TTL-based invalidation |
| [005](docs/adr/005-csharp-python-service-boundaries.md) | C# for I/O-heavy ingestion, Python for ML pipelines |
| [006](docs/adr/006-event-schema-versioning.md) | Protobuf schemas with schema registry |
| [007](docs/adr/007-observability-approach.md) | Prometheus + Grafana + OpenTelemetry |

## Project Status

All 11 milestones (M0–M10) are complete:

```
✓ M0: Repository foundation and local environment
✓ M1: Event-ingestion vertical slice
✓ M2: Event consumer and durable storage
✓ M3: Popularity ranking baseline
✓ M4: Redis caching and online features
✓ M5: Offline evaluation pipeline
✓ M6: Additional recommendation models
✓ M7: Model versioning and shadow evaluation
✓ M8: Resilience and dead-letter handling
✓ M9: Load testing and database optimization
✓ M10: Monitoring dashboard and portfolio documentation
```

## License

MIT
