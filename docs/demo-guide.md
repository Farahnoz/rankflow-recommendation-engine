# RankFlow Demo Guide

This guide covers how to record a video walkthrough of RankFlow for portfolio
review. Each demo scenario takes 2--5 minutes.

## Prerequisites

- macOS with Docker Desktop or Orbstack
- Homebrew (for k6, ffmpeg)
- Native PostgreSQL + Redis installed (Postgres.app, brew) for ranking API
- All dependencies installed (dotnet SDK 8, Python 3.9+, Node.js for k6)

## Recording Setup

### Recommended Tools

| Tool | Purpose | Install |
|------|---------|---------|
| **Kap** | Free screen recorder for macOS | `brew install --cask kap` |
| **iTerm2** | Terminal with split panes | `brew install --cask iterm2` |
| **ffmpeg** | Video processing (optional) | `brew install ffmpeg` |

### Layout (iTerm2 Split Panes)

```
┌──────────────────────┬──────────────────────┐
│   Left pane:         │   Right pane:        │
│   docker logs /      │   API responses /    │
│   service output     │   curl commands      │
├──────────────────────┼──────────────────────┤
│   Bottom pane:                               │
│   Grafana dashboard  │   (browser window)    │
│   http://localhost:3000                      │
└──────────────────────────────────────────────┘
```

### Microphone Script

Read the narration naturally. Each section below has a suggested script.

---

## Demo Scenario 1: System Architecture Walkthrough (3 min)

**Goal:** Explain the RankFlow architecture at a high level.

**Preparation:**
- Open `docs/architecture.md` in a browser or markdown viewer
- Have `docker compose ps` output ready to show all services running

**Narration script:**
> "RankFlow is a real-time event ingestion and recommendation platform
> built with a microservices architecture. Events flow from mobile apps
> through the Ingestion API (C#/ASP.NET), which validates and publishes
> them to Kafka (Redpanda). The Event Consumer (Python) reads from Kafka
> and persists events to PostgreSQL. The Feature Pipeline computes item
> popularity scores with time decay. The Ranking API (Python/FastAPI)
> serves recommendations from PostgreSQL with Redis caching. All services
> expose Prometheus metrics, which Grafana visualizes on the monitoring
> dashboard."

**Key commands to show:**
```bash
docker compose ps
make help
```

---

## Demo Scenario 2: Event Ingestion (2 min)

**Goal:** Show events being ingested through the pipeline.

**Preparation:**
- Tail ingestion API logs: `docker compose logs -f ingestion-api`
- Tail event consumer logs: `docker compose logs -f event-consumer`
- Open Grafana dashboard event ingestion panels

**Narration script:**
> "I'll send sample events through the Ingestion API. Each event is validated
> against a JSON schema, checked for duplicates via Redis, and published to
> Kafka. The Event Consumer picks it up and persists it to PostgreSQL."

**Key commands:**
```bash
# Terminal 1: watch events flow
docker compose logs -f ingestion-api event-consumer

# Terminal 2: send events
./scripts/demo.sh --ingestion

# Or manually:
curl -s -X POST http://localhost:5001/api/v1/events \
  -H "Content-Type: application/json" \
  -d '{
    "eventId": "demo-'"$(uuidgen)"'",
    "eventType": "item_view",
    "itemId": "veh_42",
    "userId": "usr_demo",
    "sessionId": "sess_demo",
    "timestamp": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
    "schemaVersion": 1,
    "metadata": {"source": "demo"}
  }' | python3 -m json.tool
```

---

## Demo Scenario 3: Ranking API (2 min)

**Goal:** Show the recommendation endpoint in action.

**Preparation:**
- Start ranking API: `PYTHONPATH=apps/ranking-api uvicorn src.main:app --host 0.0.0.0 --port 8000 --loop asyncio`
- Have curl commands ready

**Narration script:**
> "The Ranking API serves popularity-based recommendations. Requests hit
> the Redis cache first for low latency. On cache miss, we query PostgreSQL
> for item features and apply a time-decayed popularity score. The API also
> supports A/B testing through shadow evaluation — secondary models run in
> the background without affecting the primary response."

**Key commands:**
```bash
# Health check
curl -s http://localhost:8000/health | python3 -m json.tool

# Popular items
curl -s "http://localhost:8000/api/v1/popular?limit=3" | python3 -m json.tool

# Item features
curl -s http://localhost:8000/api/v1/item-features/veh_1 | python3 -m json.tool
```

---

## Demo Scenario 4: Load Test (3 min)

**Goal:** Demonstrate system performance under load.

**Preparation:**
- Open Grafana dashboard before running the test
- Have the benchmark results (`benchmarks/README.md`) ready to reference

**Narration script:**
> "I'll run a k6 load test against the Ranking API with 50 concurrent virtual
> users. The dashboard shows cache hit rates climbing as Redis warms up,
> and latency stays well under our targets. Previously, we measured 2,527
> requests per second with a P95 latency of 8 milliseconds — well within
> our SLO of 500 req/s and 200ms P95."

**Key commands:**
```bash
# Run quick load test
RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js \
  --vus 50 --duration 30s

# Show results summary
cat benchmarks/recommendation-results.json | python3 -c "
import json, sys
for line in sys.stdin:
    d = json.loads(line)
    if d.get('type') == 'Point' and 'http_req_duration' in d.get('metric', ''):
        print(json.dumps(d, indent=2))
        break
"
```

---

## Demo Scenario 5: Monitoring Dashboard (2 min)

**Goal:** Walk through the Grafana dashboard.

**Preparation:**
- Open Grafana at http://localhost:3000
- Navigate to Dashboards → RankFlow → RankFlow — System Overview
- Set time range to "Last 15 minutes"

**Narration script:**
> "The Grafana dashboard is organized into four sections. Service Health
> shows the status of each service. Event Ingestion tracks accepted,
> rejected, and duplicate events. The Ranking API section shows cache
> hit rates — currently 99.9% for popular items after the cache warmed up.
> The Event Consumer section tracks consumer lag and persistence throughput."

**Panels to highlight:**
1. Service Health (stat panels)
2. Event Processing Rate (time series)
3. Cache Hit / Miss Rate (time series)
4. Consumer Lag (stat + time series)

---

## Post-Production Tips

### Video Editing (iMovie / DaVinci Resolve / CapCut)

1. **Trim silence** — cut pauses between commands.
2. **Split screen** — terminal on left, browser (Grafana) on right.
3. **Add captions** — auto-generate subtitles for accessibility.
4. **Duration** — keep the full demo under 10 minutes. Record each scenario
   separately and stitch them together.

### Screen Recording Checklist

- [ ] Close notifications, Slack, email
- [ ] Set macOS to "Do Not Disturb"
- [ ] Use a clean terminal theme (minimal prompt, no personal info)
- [ ] Zoom terminal font to readable size (14pt+)
- [ ] Set Grafana theme to "Light" for better video contrast
- [ ] Record at 1080p 30fps minimum
- [ ] Test microphone levels before recording

### Repository Cleanup Before Recording

```bash
# Reset any local changes
git checkout -- .

# Clean build artifacts
make clean

# Fresh infrastructure
docker compose down -v
docker compose up -d --wait
```
