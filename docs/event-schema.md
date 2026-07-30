# Event Schema — RankFlow

## 1. Versioning Policy

Events are versioned using a **semantic versioning** scheme:

- `schema_version` is a string in the format `major.minor` (e.g., `"1.0"`).
- **Major version** increments indicate breaking changes (field removal, type change).
- **Minor version** increments indicate backward-compatible additions.
- Consumers MUST handle events within the same major version.
- Consumers MAY ignore unknown fields (forward compatibility within major version).
- Producers MUST always set the current schema version.

## 2. Event Envelope

Every event is wrapped in a standard envelope:

```json
{
  "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
  "schema_version": "1.0",
  "event_type": "item_view",
  "occurred_at": "2026-07-29T12:00:00.000Z",
  "received_at": "2026-07-29T12:00:01.000Z",
  "user_id": "usr_2a3b4c5d",
  "anonymous_id": "anon_f8e7d6c5",
  "session_id": "sess_b4a3c2d1",
  "item_id": "veh_9f8e7d6c",
  "source": "mobile-app",
  "metadata": {},
  "correlation_id": "corr_f1e2d3c4"
}
```

## 3. Field Specifications

### 3.1 Required Fields

| Field | Type | Format | Max Length | Description |
|---|---|---|---|---|
| `event_id` | string | UUID v4 | 36 | Globally unique event identifier |
| `schema_version` | string | `major.minor` | 8 | Schema version |
| `event_type` | string | snake_case | 64 | Type of event |
| `occurred_at` | string | ISO 8601 | 24 | When the event occurred on the client |
| `received_at` | string | ISO 8601 | 24 | When the server received the event |
| `source` | string | kebab-case | 64 | Source system identifier |

### 3.2 Optional Fields

| Field | Type | Format | Max Length | Description |
|---|---|---|---|---|
| `user_id` | string | `usr_` prefix | 64 | Authenticated user identifier |
| `anonymous_id` | string | `anon_` prefix | 64 | Unauthenticated device/session identifier |
| `session_id` | string | `sess_` prefix | 64 | Session identifier |
| `item_id` | string | Context-dependent prefix | 64 | Target item identifier |
| `metadata` | object | JSON object | 4096 bytes | Arbitrary event-specific data |
| `correlation_id` | string | UUID v4 | 36 | Trace identifier for request chains |

### 3.3 Constraints

- At least one of `user_id` or `anonymous_id` MUST be present.
- `metadata` size MUST NOT exceed 4096 bytes (serialized).
- All string fields are UTF-8 encoded.
- Timestamps MUST be in UTC with `Z` suffix.
- Unknown fields MUST be preserved during processing.

## 4. Supported Event Types (v1.0)

| Event Type | Description | Required Context |
|---|---|---|
| `item_view` | User viewed an item detail page | `user_id` or `anonymous_id`, `item_id` |
| `search` | User performed a search | `user_id` or `anonymous_id`, search query in `metadata` |
| `favorite` | User favorited an item | `user_id`, `item_id` |
| `unfavorite` | User removed an item from favorites | `user_id`, `item_id` |
| `seller_contact` | User contacted a seller | `user_id`, `item_id` |
| `purchase` | User purchased an item | `user_id`, `item_id` |
| `session_start` | User session began | `user_id` or `anonymous_id` |
| `session_end` | User session ended | `user_id` or `anonymous_id` |

### 4.1 Future Event Types

The following types are reserved for future versions:

- `rating`, `review`, `share`, `click`, `impression`, `add_to_cart`, `remove_from_cart`

## 5. Unknown Event Types

- Unknown event types MUST be accepted and persisted as raw events.
- Unknown event types SHOULD NOT be processed by feature pipelines.
- Unknown event types MUST be logged with a warning.
- This ensures forward compatibility as new event types are added.

## 6. Identifier Format

- `event_id`: UUID v4 (e.g., `e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f`)
- `user_id`: `usr_` prefix + lowercase alphanumeric (e.g., `usr_2a3b4c5d`)
- `anonymous_id`: `anon_` prefix + lowercase alphanumeric (e.g., `anon_f8e7d6c5`)
- `session_id`: `sess_` prefix + lowercase alphanumeric (e.g., `sess_b4a3c2d1`)
- `item_id`: Context-dependent prefix (e.g., `veh_` for vehicles, `prod_` for products)
- `correlation_id`: UUID v4

## 7. Protobuf Definition

```protobuf
syntax = "proto3";

package rankflow.events.v1;

message BehavioralEvent {
  string event_id = 1;
  string schema_version = 2;
  string event_type = 3;
  string occurred_at = 4;    // ISO 8601 UTC
  string received_at = 5;    // ISO 8601 UTC
  optional string user_id = 6;
  optional string anonymous_id = 7;
  optional string session_id = 8;
  optional string item_id = 9;
  string source = 10;
  map<string, string> metadata = 11;
  optional string correlation_id = 12;
}
```

## 8. Kafka Topic Configuration

| Topic | Partitions | Replication | Retention | Cleanup Policy |
|---|---|---|---|---|
| `rankflow.events.v1` | 3 | 1 (dev) | 7 days | delete |
| `rankflow.events.dead-letter` | 1 | 1 (dev) | 30 days | delete |
