# Architecture — RankFlow

## 1. System Overview

RankFlow follows a modular monolith / service-oriented architecture with clear separation between event ingestion, stream processing, batch feature computation, model training, and online serving.

```
┌─────────────────────────────────────────────────────────────────┐
│                        External Clients                          │
│              (Marketplace App, Load Tester, Curl)                 │
└────┬────────────────────────────┬────────────────────────────────┘
     │ POST /events               │ GET /recommendations?user_id=X
     ▼                            ▼
┌────────────────┐      ┌──────────────────┐
│  Ingestion API │      │   Ranking API    │
│  (C# ASP.NET)  │      │   (Python/FastAPI)│
└───────┬────────┘      └────────┬─────────┘
        │                        │
        │ Kafka produce          │ Redis cache lookup
        ▼                        ▼
┌────────────────┐      ┌──────────────────┐
│   Redpanda     │◄─────│     Redis        │
│  (Event Broker)│      │  (Cache + Online  │
└───────┬────────┘      │   Features)       │
        │               └──────────────────┘
        ▼
┌────────────────┐
│ Event Consumer │
│  (Python)      │
└───────┬────────┘
        │
        ▼
┌────────────────┐      ┌──────────────────┐
│  PostgreSQL    │◄─────│ Feature Pipeline │
│ (Durable Store)│      │  (Python, Batch)  │
└────────────────┘      └────────┬─────────┘
                                 │
                                 ▼
                        ┌──────────────────┐
                        │ Model Training   │
                        │  (Python/ML)     │
                        └────────┬─────────┘
                                 │
                                 ▼
                        ┌──────────────────┐
                        │  Model Registry  │
                        │ (Filesystem + DB) │
                        └──────────────────┘
```

## 2. Component Responsibilities

| Component | Language | Responsibility |
|---|---|---|
| Ingestion API | C# ASP.NET Core | Accept events, validate, deduplicate, produce to Kafka |
| Event Consumer | Python | Consume events from Kafka, persist to PostgreSQL |
| Feature Pipeline | Python | Batch computation of user/item feature vectors |
| Model Training | Python | Train ranking models, evaluate, version, export |
| Ranking API | Python FastAPI | Serve recommendations, cache results, fallback strategies |
| Redpanda | — | Durable event streaming (Kafka-compatible) |
| Redis | — | Cache, online feature store, session store |
| PostgreSQL | — | Primary durable storage for events, users, items, models |

## 3. Service Boundaries

- **Ingestion API**: Owns event validation, idempotency, and publishing. Does not read from the database. Does not compute features.
- **Event Consumer**: Owns event persistence. Does not validate events (already validated). Does not compute features.
- **Feature Pipeline**: Owns feature computation. Reads events from PostgreSQL. Writes features to PostgreSQL and Redis.
- **Model Training**: Owns model training and evaluation. Reads features from PostgreSQL. Writes model artifacts to disk/DB.
- **Ranking API**: Owns recommendation serving. Reads features from Redis/PostgreSQL. Loads models from registry.

## 4. Event Flow

### 4.1 Event Ingestion

```
Client              Ingestion API            Redpanda
  │                      │                      │
  │── POST /api/v1/events ──►                    │
  │                      │                      │
  │                   Validate schema            │
  │                      │                      │
  │                   Check idempotency          │
  │                      │                      │
  │                   Publish to topic           │
  │                      │────── produce ──────►│
  │                      │                      │
  │◄── 202 Accepted ──────┤                      │
  │                      │                      │
```

### 4.2 Event Consumption

```
  Redpanda          Event Consumer           PostgreSQL
    │                      │                      │
    │── consume ──────────►│                      │
    │                      │                      │
    │                   Parse event                │
    │                      │                      │
    │                   Deduplicate (DB check)     │
    │                      │                      │
    │                   INSERT raw event           │
    │                      │─────────────────────►│
    │                      │                      │
    │◄── commit offset ────┤                      │
    │                      │                      │
```

### 4.3 Online Recommendation

```
Client            Ranking API              Redis            PostgreSQL
  │                    │                      │                  │
  │── GET /recommend?──►                      │                  │
  │    user_id=X       │                      │                  │
  │                    │── CHECK cache ──────►│                  │
  │                    │◄── cached result ────│  (HIT - return)  │
  │                    │                      │                  │
  │                    │── LOAD user features─►│  (MISS)         │
  │                    │◄── features ─────────│                  │
  │                    │                      │                  │
  │                    │── LOAD item features─►│                 │
  │                    │◄── features ─────────│                  │
  │                    │                      │                  │
  │                    │── Model score ───────┤                  │
  │                    │                      │                  │
  │                    │── STORE result ─────►│                 │
  │◄── ranked items ───┤                      │                  │
```

## 5. Failure and Retry Flow

```
                    ┌──────────────┐
                    │  Produce to  │
                    │    Kafka     │
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
           Success     Transient     Persistent
                       Error         Error
              │            │            │
              │       Retry (3x)    Dead-Letter
              │       exponential    Queue + Alert
              │       backoff
              ▼
        Client receives
        202 Accepted
```

## 6. Data Flow Diagram

```
┌──────────┐    ┌──────────────┐    ┌────────────┐    ┌──────────────┐
│  Client  │───►│ Ingestion API│───►│  Redpanda  │───►│    Event     │
│  Events  │    │  (validate,  │    │  (durable  │    │  Consumer    │
│          │    │  dedup)      │    │   queue)   │    │  (persist)   │
└──────────┘    └──────────────┘    └────────────┘    └──────┬───────┘
                                                             │
                                                             ▼
┌──────────┐    ┌──────────────┐    ┌────────────┐    ┌──────────────┐
│  Client  │◄───│  Ranking API │◄───│    Redis   │◄───│ PostgreSQL   │
│  Recs    │    │  (serve)     │    │  (cache +  │    │ (events +    │
│          │    │              │    │  features) │    │  features)   │
└──────────┘    └──────────────┘    └────────────┘    └──────┬───────┘
                                                             │
                                                             ▼
                                                    ┌──────────────┐
                                                    │   Feature    │
                                                    │   Pipeline   │
                                                    └──────┬───────┘
                                                           │
                                                           ▼
                                                    ┌──────────────┐
                                                    │    Model     │
                                                    │   Training   │
                                                    └──────────────┘
```

## 7. Architecture Decisions

See [docs/adr/](adr/) for individual Architecture Decision Records.

Key decisions:
- **Redpanda** over Apache Kafka for simplicity (single binary, no ZooKeeper).
- **Entity Framework Core** for C# data access (productivity, migrations).
- **SQLAlchemy 2** for Python data access (mature, async support).
- **Idempotency via composite unique constraint** on event_id + source.
- **Redis caching** with TTL-based invalidation and cache-aside pattern.
- **Protobuf schemas** for strongly typed event contracts between services.
