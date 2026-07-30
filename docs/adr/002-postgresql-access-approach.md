# ADR-002: PostgreSQL Access Approach

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

RankFlow uses PostgreSQL for durable event storage and feature data. The C# ingestion API and Python services both need database access.

## Options Considered

### C# — Entity Framework Core vs Dapper

| Option | Pros | Cons |
|---|---|---|
| **Entity Framework Core** | Strong typing, migrations, LINQ, less boilerplate | Heavier, possible N+1 issues |
| **Dapper** | Fast, explicit SQL, lightweight | Manual SQL, no migrations built-in |

### Python — SQLAlchemy 2 vs raw psycopg2

| Option | Pros | Cons |
|---|---|---|
| **SQLAlchemy 2** | ORM + Core, async support, migrations (Alembic) | Learning curve |
| **psycopg2** | Simple, fast | No ORM, manual everything |

## Decision

- **C# Ingestion API**: Entity Framework Core (for migrations, productivity).
- **Python services**: SQLAlchemy 2 (async Core for consumers, ORM for feature pipeline).
- **Migrations**: EF Core migrations for C#, Alembic for Python (synchronized manually).

## Rationale

1. **EF Core** provides schema migrations and reduces SQL boilerplate in the ingestion API.
2. **SQLAlchemy 2** provides mature async PostgreSQL access for the Python consumer.
3. Both are widely adopted and well-documented.
4. The ingestion API does minimal DB writes (idempotency check only), so EF Core overhead is negligible.

## Consequences

- Two migration systems to maintain (EF Core + Alembic).
- Schema changes must be applied to both.
- Dapper could replace EF Core later if performance requires it.

## Compliance

Services using EF Core: Ingestion API (idempotency).
Services using SQLAlchemy: Event Consumer, Feature Pipeline, Model Training, Ranking API.
