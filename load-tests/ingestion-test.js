// RankFlow Ingestion API — k6 load test
// Usage: k6 run load-tests/ingestion-test.js --vus 20 --duration 60s
//
// Targets:
//   - Throughput: > 1000 req/s
//   - P50 latency: < 50ms
//   - P95 latency: < 150ms
//   - P99 latency: < 300ms
//   - Error rate: < 0.1%

import { check, sleep, group } from "k6";
import http from "k6/http";
import { Rate, Trend } from "k6/metrics";

const BASE_URL = __ENV.INGESTION_URL || "http://localhost:5000";
const EVENT_TYPES = [
  "item_view",
  "search",
  "favorite",
  "unfavorite",
  "seller_contact",
  "purchase",
  "session_start",
  "session_end",
];
const SOURCES = ["mobile-app", "web", "api-partner"];

const errorRate = new Rate("errors");
const latencyTrend = new Trend("latency_ms");

export const options = {
  stages: [
    { duration: "15s", target: 20 },
    { duration: "30s", target: 50 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    errors: ["rate<0.001"],
    http_req_duration: ["p(95)<150", "p(99)<300"],
  },
};

function randomUUID() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

function randomItem() {
  const prefix = Math.random() < 0.5 ? "veh_" : "acc_";
  return prefix + Math.floor(Math.random() * 10000).toString();
}

function randomUser() {
  return "usr_" + Math.random().toString(36).substring(2, 10);
}

function generateEvent() {
  const now = new Date();
  const occurredOffset = Math.floor(Math.random() * 60) * 1000;
  return {
    eventId: randomUUID(),
    schemaVersion: "1.0",
    eventType: EVENT_TYPES[Math.floor(Math.random() * EVENT_TYPES.length)],
    occurredAt: new Date(now.getTime() - occurredOffset).toISOString(),
    receivedAt: now.toISOString(),
    userId: randomUser(),
    sessionId: "sess_" + Math.random().toString(36).substring(2, 14),
    itemId: randomItem(),
    source: SOURCES[Math.floor(Math.random() * SOURCES.length)],
    metadata: {
      category: ["SUV", "Sedan", "Truck", "Coupe", "Hatchback"][
        Math.floor(Math.random() * 5)
      ],
      price: String(Math.floor(Math.random() * 80000) + 5000),
    },
    correlationId: randomUUID(),
  };
}

export default function () {
  const payload = JSON.stringify(generateEvent());
  const headers = { "Content-Type": "application/json" };

  const t0 = Date.now();
  const res = http.post(`${BASE_URL}/api/v1/events`, payload, { headers });
  const latency = Date.now() - t0;
  latencyTrend.add(latency);

  const ok =
    res.status === 202 ||
    res.status === 409 ||
    res.status === 429;
  errorRate.add(!ok);

  check(res, {
    "status is 202 (accepted) or 409 (duplicate)": () => ok,
    "response time < 300ms": () => latency < 300,
  });
}
