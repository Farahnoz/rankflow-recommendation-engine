-- RankFlow Database Initialization
-- This runs on first PostgreSQL container startup.

CREATE TABLE IF NOT EXISTS raw_events (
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
    metadata        JSONB DEFAULT '{}'::jsonb,
    correlation_id  VARCHAR(36),
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT at_least_one_user CHECK (
        user_id IS NOT NULL OR anonymous_id IS NOT NULL
    )
);

CREATE TABLE IF NOT EXISTS event_deduplication (
    event_id           UUID NOT NULL,
    source             VARCHAR(64) NOT NULL,
    processed_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    consumer_partition INTEGER NOT NULL DEFAULT 0,
    consumer_offset    BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (event_id, source)
);

CREATE TABLE IF NOT EXISTS user_features (
    user_id              VARCHAR(64) PRIMARY KEY,
    total_views          FLOAT DEFAULT 0,
    total_favorites      FLOAT DEFAULT 0,
    total_purchases      FLOAT DEFAULT 0,
    total_searches       FLOAT DEFAULT 0,
    avg_session_duration FLOAT DEFAULT 0,
    category_preferences JSONB DEFAULT '{}'::jsonb,
    recent_item_ids      JSONB DEFAULT '[]'::jsonb,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS item_features (
    item_id          VARCHAR(64) PRIMARY KEY,
    view_count       FLOAT DEFAULT 0,
    favorite_count   FLOAT DEFAULT 0,
    purchase_count   FLOAT DEFAULT 0,
    contact_count    FLOAT DEFAULT 0,
    popularity_score FLOAT DEFAULT 0,
    avg_rating       FLOAT DEFAULT 0,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS models (
    model_id   SERIAL PRIMARY KEY,
    model_name VARCHAR(128) NOT NULL UNIQUE,
    model_type VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS model_versions (
    version_id    SERIAL PRIMARY KEY,
    model_id      INTEGER NOT NULL REFERENCES models(model_id),
    version_tag   VARCHAR(64) NOT NULL,
    artifact_path TEXT NOT NULL,
    precision_at_k FLOAT,
    recall_at_k   FLOAT,
    ndcg_at_k     FLOAT,
    is_active     BOOLEAN NOT NULL DEFAULT FALSE,
    trained_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(model_id, version_tag)
);

CREATE TABLE IF NOT EXISTS recommendations (
    id                BIGSERIAL PRIMARY KEY,
    user_id           VARCHAR(64) NOT NULL,
    item_ids_json     JSONB NOT NULL,
    model_version_tag VARCHAR(64) NOT NULL,
    score             FLOAT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at        TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS shadow_comparison_results (
    id                BIGSERIAL PRIMARY KEY,
    primary_model     VARCHAR(128) NOT NULL,
    shadow_model      VARCHAR(128) NOT NULL,
    user_id           VARCHAR(64),
    primary_items     JSONB NOT NULL,
    shadow_items      JSONB NOT NULL,
    overlap_count     INTEGER NOT NULL DEFAULT 0,
    overlap_at_1      BOOLEAN NOT NULL DEFAULT FALSE,
    latency_seconds   FLOAT NOT NULL DEFAULT 0,
    evaluated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_shadow_comparison_evaluated_at ON shadow_comparison_results(evaluated_at DESC);

CREATE INDEX IF NOT EXISTS idx_raw_events_event_type ON raw_events(event_type);
CREATE INDEX IF NOT EXISTS idx_raw_events_user_id ON raw_events(user_id);
CREATE INDEX IF NOT EXISTS idx_raw_events_item_id ON raw_events(item_id);
CREATE INDEX IF NOT EXISTS idx_raw_events_occurred_at ON raw_events(occurred_at);

-- M9: Composite indexes for feature computation and popularity scoring
CREATE INDEX IF NOT EXISTS idx_raw_events_user_occurred ON raw_events(user_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_raw_events_item_occurred ON raw_events(item_id, occurred_at);

CREATE INDEX IF NOT EXISTS idx_recommendations_user_id ON recommendations(user_id);
CREATE INDEX IF NOT EXISTS idx_recommendations_expires_at ON recommendations(expires_at);

-- Indexes on dead_letter_events and consumer_offsets are created by the
-- event consumer service when it creates those tables.
