// RankFlow Ranking API — k6 load test
// Usage: k6 run load-tests/recommendation-test.js --vus 50 --duration 60s
//
// Targets:
//   - Throughput: > 500 req/s
//   - P50 latency: < 50ms
//   - P95 latency: < 200ms
//   - P99 latency: < 500ms
//   - Error rate: < 0.1%

import { check, sleep, group } from "k6";
import http from "k6/http";
import { Rate, Trend } from "k6/metrics";

const BASE_URL = __ENV.RANKING_URL || "http://localhost:8000";
const LIMITS = [5, 10, 20, 50];

const errorRate = new Rate("errors");
const cacheHitRate = new Rate("cache_hits");
const popularLatency = new Trend("popular_latency_ms");
const featureLatency = new Trend("feature_latency_ms");

export const options = {
  stages: [
    { duration: "15s", target: 20 },
    { duration: "30s", target: 100 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    errors: ["rate<0.001"],
    popular_latency_ms: ["p(95)<200", "p(99)<500"],
  },
};

function randomUser() {
  return "usr_" + Math.random().toString(36).substring(2, 10);
}

function randomItem() {
  return (
    (Math.random() < 0.5 ? "veh_" : "acc_") +
    Math.floor(Math.random() * 1000).toString()
  );
}

export default function () {
  group("popular", function () {
    const limit = LIMITS[Math.floor(Math.random() * LIMITS.length)];
    const user_id = randomUser();
    const t0 = Date.now();
    const res = http.get(
      `${BASE_URL}/api/v1/popular?limit=${limit}&user_id=${user_id}`,
    );
    const latency = Date.now() - t0;
    popularLatency.add(latency);

    const ok = res.status === 200;
    errorRate.add(!ok);

    check(res, {
      "popular status is 200": () => ok,
      "popular response time < 500ms": () => latency < 500,
    });

    if (ok) {
      try {
        const body = JSON.parse(res.body);
        check(body, {
          "has items array": () => Array.isArray(body.items),
          "item count <= limit": () => body.items.length <= limit,
        });
      } catch (_) {}
    }
  });

  group("item-features", function () {
    const item_id = randomItem();
    const t0 = Date.now();
    const res = http.get(`${BASE_URL}/api/v1/item-features/${item_id}`);
    const latency = Date.now() - t0;
    featureLatency.add(latency);

    check(res, {
      "features status is 200 or 404": () =>
        res.status === 200 || res.status === 404,
    });
  });
}
