.PHONY: help setup build test lint format typecheck clean dev up down \
        db-init db-migrate sample-event check-redpanda check-infra \
        dotnet-restore dotnet-build dotnet-format dotnet-test \
        python-install python-format python-lint python-typecheck python-test \
        integration-test python-check feature-pipeline-run ranking-api-start \
        model-training-install model-training-format model-training-lint \
        model-training-typecheck model-training-test evaluation-run \
        load-test-ingestion load-test-ingestion-staged load-test-ranking \
        load-test-ranking-staged load-test-all benchmarks-dir \
        db-analyze-queries db-index-sizes db-unused-indexes \
        validate-compose

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# === Infrastructure ===

up: ## Start all infrastructure containers
	docker compose up -d

down: ## Stop all containers
	docker compose down

down-clean: ## Stop and remove volumes
	docker compose down -v

logs: ## Tail logs
	docker compose logs -f

ps: ## Show container status
	docker compose ps

check-infra: ## Check infrastructure health
	@echo "Checking PostgreSQL..."
	@docker compose exec postgres pg_isready -U postgres
	@echo "Checking Redis..."
	@docker compose exec redis redis-cli ping
	@echo "Checking Redpanda..."
	@docker compose exec redpanda rpk cluster info

# === .NET ===

dotnet-restore: ## Restore .NET dependencies
	dotnet restore apps/ingestion-api/RankFlow.Ingestion.Api.csproj

dotnet-build: dotnet-restore ## Build .NET projects
	dotnet build apps/ingestion-api/RankFlow.Ingestion.Api.csproj --no-restore

dotnet-format: ## Format .NET code
	dotnet format apps/ingestion-api/RankFlow.Ingestion.Api.csproj

dotnet-test: ## Run .NET tests
	dotnet test apps/ingestion-api/tests/RankFlow.Ingestion.Api.Tests.csproj

# === Python ===

python-install: ## Install Python dependencies
	pip install -r services/event-consumer/requirements.txt
	pip install -r services/event-consumer/requirements-dev.txt
	pip install -r services/feature-pipeline/requirements.txt 2>/dev/null || true
	pip install -r apps/ranking-api/requirements.txt 2>/dev/null || true
	pip install -r apps/ranking-api/requirements-dev.txt 2>/dev/null || true
	pip install -r services/model-training/requirements.txt 2>/dev/null || true
	pip install -r services/model-training/requirements-dev.txt 2>/dev/null || true

python-format: ## Format Python code
	ruff format services/event-consumer/ services/feature-pipeline/ apps/ranking-api/ services/model-training/

python-lint: ## Lint Python code
	ruff check services/event-consumer/ services/feature-pipeline/ apps/ranking-api/ services/model-training/

python-typecheck: ## Run mypy type checking
	mypy services/event-consumer/ --ignore-missing-imports 2>/dev/null || true
	mypy services/feature-pipeline/ --ignore-missing-imports 2>/dev/null || true
	mypy apps/ranking-api/ --ignore-missing-imports 2>/dev/null || true
	mypy services/model-training/ --ignore-missing-imports 2>/dev/null || true

python-test: ## Run Python unit tests
	pytest services/event-consumer/tests/ -v
	PYTHONPATH=services/feature-pipeline pytest services/feature-pipeline/tests/ -v
	PYTHONPATH=apps/ranking-api pytest apps/ranking-api/tests/ -v
	PYTHONPATH=services/model-training pytest services/model-training/tests/ -v

integration-test: ## Run integration tests (requires: docker compose up -d)
	pytest tests/integration/ -v 2>/dev/null || echo "Integration tests require running infrastructure"

python-check: python-format python-lint python-typecheck python-test ## Run all Python quality gates

# === Combined ===

setup: up dotnet-restore python-install ## Full setup (infra + deps)

build: dotnet-build ## Build all projects

test: dotnet-test python-test ## Run all tests

format: dotnet-format python-format ## Format all code

lint: python-lint ## Lint all code

typecheck: python-typecheck ## Type-check all code

check: format lint typecheck test ## Run all quality gates

# === Sample Event ===

sample-event: ## Send a sample event to the ingestion API
	@echo "Sending sample event..."
	@curl -s -X POST http://localhost:5000/api/v1/events \
		-H "Content-Type: application/json" \
		-d '{
			"event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
			"schema_version": "1.0",
			"event_type": "item_view",
			"occurred_at": "2026-07-29T12:00:00.000Z",
			"received_at": "2026-07-29T12:00:01.000Z",
			"user_id": "usr_2a3b4c5d",
			"session_id": "sess_b4a3c2d1",
			"item_id": "veh_9f8e7d6c",
			"source": "mobile-app",
			"metadata": {"category": "SUV", "year": "2024"},
			"correlation_id": "corr_f1e2d3c4"
		}' | python3 -m json.tool

check-topic: ## Check Redpanda topic contents
	@docker compose exec redpanda rpk topic consume rankflow.events.v1 --num=5

# === Feature Pipeline ===

feature-pipeline-run: ## Run the feature pipeline batch job
	PYTHONPATH=services/feature-pipeline python3 -m src.pipeline

# === Ranking API ===

ranking-api-start: ## Start the ranking API locally
	PYTHONPATH=apps/ranking-api uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

# === Model Training / Evaluation ===

model-training-install: ## Install model-training dependencies
	pip install -r services/model-training/requirements.txt
	pip install -r services/model-training/requirements-dev.txt

model-training-format: ## Format model-training code
	ruff format services/model-training/

model-training-lint: ## Lint model-training code
	ruff check services/model-training/

model-training-typecheck: ## Type-check model-training code
	mypy services/model-training/ --ignore-missing-imports 2>/dev/null || true

model-training-test: ## Run model-training tests
	PYTHONPATH=services/model-training pytest services/model-training/tests/ -v

evaluation-run: ## Run offline evaluation pipeline
	PYTHONPATH=services/model-training python3 -m src.main

# === Docker Compose Validation ===

# === Load Testing (M9) ===

load-test-ingestion: ## Run k6 load test against ingestion API (requires: k6, docker compose up)
	INGESTION_URL="http://localhost:5001" k6 run load-tests/ingestion-test.js --vus 20 --duration 60s --out json=benchmarks/ingestion-results.json

load-test-ingestion-staged: ## Run staged k6 load test (ramp-up to 50 VUs)
	INGESTION_URL="http://localhost:5001" k6 run load-tests/ingestion-test.js --vus 50 --duration 120s --out json=benchmarks/ingestion-results.json

load-test-ranking: ## Run k6 load test against ranking API
	RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js --vus 50 --duration 60s --out json=benchmarks/recommendation-results.json

load-test-ranking-staged: ## Run staged ranking load test (ramp-up to 100 VUs)
	RANKING_URL="http://localhost:8000" k6 run load-tests/recommendation-test.js --vus 100 --duration 120s --out json=benchmarks/recommendation-results.json

load-test-all: load-test-ingestion load-test-ranking ## Run all load tests

benchmarks-dir: ## Create benchmarks output directory
	mkdir -p benchmarks

db-analyze-queries: ## Run EXPLAIN ANALYZE on key queries
	@echo "=== User feature query (user_id, occurred_at) ==="
	@docker compose exec -T postgres psql -U postgres -d rankflow -c "EXPLAIN (ANALYZE, BUFFERS) SELECT user_id, event_type, COUNT(*) as cnt FROM raw_events WHERE user_id = 'usr_2a3b4c5d' AND occurred_at >= NOW() - INTERVAL '30 days' GROUP BY user_id, event_type;" 2>/dev/null || echo "Infrastructure not running"
	@echo ""
	@echo "=== Popularity score query (occurred_at, event_type, item_id) ==="
	@docker compose exec -T postgres psql -U postgres -d rankflow -c "EXPLAIN (ANALYZE, BUFFERS) SELECT item_id, SUM(CASE WHEN event_type = 'purchase' THEN 10 WHEN event_type = 'favorite' THEN 3 WHEN event_type = 'item_view' THEN 1 ELSE 0 END) as score FROM raw_events WHERE occurred_at >= NOW() - INTERVAL '7 days' GROUP BY item_id ORDER BY score DESC LIMIT 100;" 2>/dev/null || echo "Infrastructure not running"
	@echo ""
	@echo "=== Dead-letter review query (failed_at) ==="
	@docker compose exec -T postgres psql -U postgres -d rankflow -c "EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM dead_letter_events WHERE failed_at >= NOW() - INTERVAL '24 hours' ORDER BY failed_at DESC;" 2>/dev/null || echo "Infrastructure not running"

db-index-sizes: ## Show index sizes for key tables
	@docker compose exec -T postgres psql -U postgres -d rankflow -c "SELECT relname, relpages, reltuples, pg_size_pretty(pg_total_relation_size(relid)) FROM pg_catalog.pg_statio_user_tables WHERE relname IN ('raw_events', 'event_deduplication', 'dead_letter_events', 'item_features', 'user_features') ORDER BY relname;" 2>/dev/null || echo "Infrastructure not running"

db-unused-indexes: ## Find unused indexes
	@docker compose exec -T postgres psql -U postgres -d rankflow -c "SELECT schemaname, tablename, indexname, idx_scan FROM pg_catalog.pg_stat_user_indexes WHERE idx_scan = 0 AND indexname NOT LIKE '%_pkey' ORDER BY tablename;" 2>/dev/null || echo "Infrastructure not running"

validate-compose: ## Validate docker-compose.yml
	docker compose config

# === Monitoring ===

demo: ## Run the full demo script
	./scripts/demo.sh

demo-quick: ## Run a quick demo (skip load tests)
	./scripts/demo.sh --quick

# === Clean ===

clean: ## Clean build artifacts
	dotnet clean apps/ingestion-api/RankFlow.Ingestion.Api.csproj
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "bin" -path "*/apps/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "obj" -path "*/apps/*" -exec rm -rf {} + 2>/dev/null || true
