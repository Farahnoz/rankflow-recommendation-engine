# ADR-006: Event Schema Versioning

**Status:** Accepted  
**Date:** 2026-07-29  
**Deciders:** Lead Architect

## Context

As RankFlow evolves, event schemas will change. The system must handle multiple schema versions simultaneously during rolling upgrades.

## Decision

### Versioning Scheme

- Schema version format: `major.minor` (e.g., `"1.0"`, `"1.1"`, `"2.0"`)
- **Major version**: Breaking changes (field removal, type change, required → optional).
- **Minor version**: Backward-compatible additions (new optional fields).

### Compatibility Policy

| Change | Major | Minor | Example |
|---|---|---|---|
| Add optional field | No | Yes | New `metadata` field |
| Add required field | Yes | No | New mandatory property |
| Remove field | Yes | No | Deprecated field removal |
| Rename field | Yes | No | `user_id` → `actor_id` |
| Change field type | Yes | No | String → Integer |
| Add new event type | No | Yes | New event_type value |

### Producer Rules

1. Always send the latest `schema_version`.
2. Never remove fields — mark them as deprecated and eventually remove in a major version.
3. Backward-compatible changes only within a major version.

### Consumer Rules

1. Accept any event within the supported major version.
2. Ignore unknown fields (forward compatibility).
3. Log a warning for unknown event types.
4. Consumer MUST specify which major versions it supports.

### Validation

- Schema validation at the ingestion API boundary using Protobuf descriptors.
- Stored as JSONB with `schema_version` column for query flexibility.
- Metadata is stored as JSONB, allowing future fields without schema changes.

### Protobuf Evolution

```protobuf
// v1.0 — Initial schema
message BehavioralEvent {
  string event_id = 1;
  string schema_version = 2;
  string event_type = 3;
  // ... other fields
}

// v1.1 — Added optional correlation_id
message BehavioralEvent {
  string event_id = 1;
  string schema_version = 2;
  string event_type = 3;
  // ... other fields
  optional string correlation_id = 12;  // Added in v1.1
}
```

## Rationale

1. **major.minor** is simpler than full semver for event schemas.
2. **JSONB storage** allows flexible schema evolution.
3. **Protobuf** provides typed validation at the wire level.
4. Field numbers in Protobuf ensure backward compatibility (never reuse a deleted number).

## Consequences

- Schema version is explicitly tracked in every event.
- Consumers must handle multiple versions or explicitly reject them.
- Downstream feature pipelines must map older versions to current feature logic.

## Compliance

`schema_version` field in every event envelope.
