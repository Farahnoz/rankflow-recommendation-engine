# Data Model — RankFlow

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    Event ||--o{ EventDeduplication : has
    Event ||--o{ UserFeature : generates
    Event ||--o{ ItemFeature : generates
    User ||--o{ Event : performs
    Item ||--o{ Event : targets
    User ||--o{ Recommendation : receives
    Model ||--o{ ModelVersion : tracks
    ModelVersion ||--o{ Recommendation : scores

    Event {
        uuid event_id PK
        string schema_version
        string event_type
        timestamp occurred_at
        timestamp received_at
        string user_id FK
        string anonymous_id
        string session_id
        string item_id FK
        string source
        jsonb metadata
        string correlation_id
        timestamp ingested_at
    }

    EventDeduplication {
        uuid event_id PK
        string source
        timestamp processed_at
        int consumer_partition
        bigint consumer_offset
    }

    User {
        string user_id PK
        string anonymous_ids
        timestamp first_seen
        timestamp last_seen
    }

    Item {
        string item_id PK
        string category
        string metadata_json
        timestamp created_at
    }

    UserFeature {
        string user_id PK
        float total_views
        float total_favorites
        float total_purchases
        float total_searches
        float avg_session_duration
        jsonb category_preferences
        jsonb recent_item_ids
        timestamp updated_at
    }

    ItemFeature {
        string item_id PK
        float view_count
        float favorite_count
        float purchase_count
        float contact_count
        float popularity_score
        float avg_rating
        timestamp updated_at
    }

    Model {
        int model_id PK
        string model_name
        string model_type
        timestamp created_at
    }

    ModelVersion {
        int version_id PK
        int model_id FK
        string version_tag
        string artifact_path
        float precision_at_k
        float recall_at_k
        float ndcg_at_k
        timestamp trained_at
    }

    Recommendation {
        bigint id PK
        string user_id FK
        string item_ids_json
        string model_version_tag
        float score
        timestamp created_at
        timestamp expires_at
    }
```

## 2. PostgreSQL Schema

### 2.1 Events Table

```sql
CREATE TABLE raw_events (
    event_id        UUID PRIMARY KEY,
    schema_version  VARCHAR(8) NOT NULL,
    event_type      VARCHAR(64) NOT NULL,
    occurred_at     TIMESTAMPTZ NOT NULL,
    received_at     TIMESTAMPTZ NOT NULL,
    user_id         VARCHAR(64),
    anonymous_id    VARCHAR(64),
    session_id      VARCHAR(64),
    item_id         VARCHAR(64),
    source          VARCHAR(64) NOT NULL,
    metadata        JSONB DEFAULT '{}',
    correlation_id  VARCHAR(36),
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT at_least_one_user CHECK (
        user_id IS NOT NULL OR anonymous_id IS NOT NULL
    )
);

CREATE INDEX idx_raw_events_event_type ON raw_events(event_type);
CREATE INDEX idx_raw_events_user_id ON raw_events(user_id);
CREATE INDEX idx_raw_events_item_id ON raw_events(item_id);
CREATE INDEX idx_raw_events_occurred_at ON raw_events(occurred_at);
```

### 2.2 Event Deduplication Table

```sql
CREATE TABLE event_deduplication (
    event_id           UUID NOT NULL,
    source             VARCHAR(64) NOT NULL,
    processed_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    consumer_partition INTEGER NOT NULL DEFAULT 0,
    consumer_offset    BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (event_id, source)
);
```

### 2.3 Features Tables

```sql
CREATE TABLE user_features (
    user_id             VARCHAR(64) PRIMARY KEY,
    total_views         FLOAT DEFAULT 0,
    total_favorites     FLOAT DEFAULT 0,
    total_purchases     FLOAT DEFAULT 0,
    total_searches      FLOAT DEFAULT 0,
    avg_session_duration FLOAT DEFAULT 0,
    category_preferences JSONB DEFAULT '{}',
    recent_item_ids     JSONB DEFAULT '[]',
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE item_features (
    item_id          VARCHAR(64) PRIMARY KEY,
    view_count       FLOAT DEFAULT 0,
    favorite_count   FLOAT DEFAULT 0,
    purchase_count   FLOAT DEFAULT 0,
    contact_count    FLOAT DEFAULT 0,
    popularity_score FLOAT DEFAULT 0,
    avg_rating       FLOAT DEFAULT 0,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 2.4 Model Registry Tables

```sql
CREATE TABLE models (
    model_id   SERIAL PRIMARY KEY,
    model_name VARCHAR(128) NOT NULL UNIQUE,
    model_type VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE model_versions (
    version_id    SERIAL PRIMARY KEY,
    model_id      INTEGER NOT NULL REFERENCES models(model_id),
    version_tag   VARCHAR(64) NOT NULL,
    artifact_path TEXT NOT NULL,
    precision_at_k FLOAT,
    recall_at_k   FLOAT,
    ndcg_at_k     FLOAT,
    trained_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(model_id, version_tag)
);
```

### 2.5 Recommendations Cache Table

```sql
CREATE TABLE recommendations (
    id                BIGSERIAL PRIMARY KEY,
    user_id           VARCHAR(64) NOT NULL,
    item_ids_json     JSONB NOT NULL,
    model_version_tag VARCHAR(64) NOT NULL,
    score             FLOAT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at        TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_user FOREIGN KEY (user_id) REFERENCES user_features(user_id)
);

CREATE INDEX idx_recommendations_user_id ON recommendations(user_id);
CREATE INDEX idx_recommendations_expires_at ON recommendations(expires_at);
```

## 3. Redis Data Structures

### 3.1 Cache-Aside Pattern

| Key Pattern | Type | TTL | Description |
|---|---|---|---|
| `rec:user:{user_id}` | String (JSON) | 5 minutes | Ranked recommendations for user |
| `feature:user:{user_id}` | Hash | 1 hour | User feature vector |
| `feature:item:{item_id}` | Hash | 1 hour | Item feature vector |
| `popular:items` | Sorted Set | 1 hour | Global popularity ranking |

### 3.2 Rate Limiting

| Key Pattern | Type | TTL | Description |
|---|---|---|---|
| `ratelimit:{client_ip}` | String (counter) | 1 second | Request count per IP |
| `ratelimit:api:{api_key}` | String (counter) | 1 minute | Request count per API key |
