#!/usr/bin/env bash
set -euo pipefail

# RankFlow Demo Script
# ====================
# This script runs the full RankFlow demo: infrastructure, ingestion,
# ranking, and monitoring.
#
# Usage:
#   ./scripts/demo.sh              # Full demo
#   ./scripts/demo.sh --quick      # Skip load tests, just verify services
#   ./scripts/demo.sh --ingestion  # Demo ingestion pipeline only
#   ./scripts/demo.sh --ranking    # Demo ranking API only

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$SCRIPT_DIR"

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[$(date +%H:%M:%S)]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
info() { echo -e "${BLUE}[INFO]${NC} $1"; }

cleanup() {
  log "Shutting down services..."
  docker compose down --remove-orphans 2>/dev/null || true
  kill %1 2>/dev/null || true

  # Kill ranking API if running natively
  lsof -ti:8000 | xargs kill 2>/dev/null || true
}
trap cleanup EXIT

run_ingestion_demo() {
  log "=== Event Ingestion Demo ==="

  if ! docker compose ps --status running | grep -q ingestion-api; then
    warn "Ingestion API is not running. Start with: make up"
    return
  fi

  INGESTION_URL="${INGESTION_URL:-http://localhost:5001}"

  log "Sending sample events to ingestion API..."
  for i in $(seq 1 5); do
    curl -s -X POST "$INGESTION_URL/api/v1/events" \
      -H "Content-Type: application/json" \
      -d '{
        "eventId": "demo-'"$i"'-'"$(uuidgen | tr '[:upper:]' '[:lower:]')"'",
        "eventType": "item_view",
        "itemId": "veh_'"$((RANDOM % 1000))"'",
        "userId": "usr_demo",
        "sessionId": "sess_demo",
        "timestamp": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
        "schemaVersion": 1,
        "metadata": {
          "source": "demo-script",
          "test": "true"
        }
      }' | python3 -m json.tool 2>/dev/null || echo "(sent)"
  done

  log "Checking ingestion API health..."
  curl -s "$INGESTION_URL/health" | python3 -m json.tool

  log "Ingestion demo complete."
}

run_ranking_demo() {
  log "=== Ranking API Demo ==="

  RANKING_URL="${RANKING_URL:-http://localhost:8000}"

  if ! curl -sf "$RANKING_URL/health" > /dev/null 2>&1; then
    warn "Ranking API is not running."
    warn "Start it with: PYTHONPATH=apps/ranking-api uvicorn src.main:app --host 0.0.0.0 --port 8000 --loop asyncio"
    return
  fi

  log "Fetching popular items..."
  curl -s "$RANKING_URL/api/v1/popular?limit=3" | python3 -m json.tool

  log ""
  log "Fetching item features..."
  curl -s "$RANKING_URL/api/v1/item-features/veh_1" | python3 -m json.tool

  log ""
  log "Listing available models..."
  curl -s "$RANKING_URL/api/v1/models" | python3 -m json.tool

  log "Ranking API demo complete."
}

run_monitoring_demo() {
  log "=== Monitoring Demo ==="

  if curl -sf http://localhost:3000/api/health > /dev/null 2>&1; then
    log "Grafana is running at http://localhost:3000"
    log "Dashboard: RankFlow — System Overview"
    log "Login: admin / admin"
  else
    warn "Grafana is not running. Start with: docker compose up -d grafana"
  fi

  if curl -sf http://localhost:9090/-/ready > /dev/null 2>&1; then
    log "Prometheus is running at http://localhost:9090"
  else
    warn "Prometheus is not running."
  fi

  log "Monitoring demo complete."
}

run_load_test() {
  log "=== Quick Load Test ==="

  if ! command -v k6 &> /dev/null; then
    warn "k6 is not installed. Install with: brew install k6"
    return
  fi

  if curl -sf "http://localhost:8000/health" > /dev/null 2>&1; then
    log "Running ranking load test (10s)..."
    RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js \
      --vus 10 --duration 10s --summary-export /tmp/k6-summary.json \
      2>&1 | tail -20
  else
    warn "Ranking API not running, skipping ranking load test."
  fi

  log "Load test complete."
}

# --- Main ---

log "RankFlow Demo"
log "============="

case "${1:-full}" in
  --quick)
    run_ingestion_demo
    run_ranking_demo
    run_monitoring_demo
    ;;
  --ingestion)
    run_ingestion_demo
    ;;
  --ranking)
    run_ranking_demo
    ;;
  --monitoring)
    run_monitoring_demo
    ;;
  --load-test)
    run_load_test
    ;;
  full|*)
    docker compose up -d --wait 2>/dev/null || true
    run_ingestion_demo
    run_ranking_demo
    run_monitoring_demo
    run_load_test
    ;;
esac

log "Demo complete."
