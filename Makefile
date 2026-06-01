.PHONY: up down build simulate test logs clean help

# ─── Colors ───────────────────────────────────────────────
GREEN  = \033[0;32m
YELLOW = \033[0;33m
NC     = \033[0m

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "$(GREEN)%-20s$(NC) %s\n", $$1, $$2}'

up: ## Start the full stack (Docker)
	@echo "$(YELLOW)Starting Hadoop Monitor stack...$(NC)"
	docker-compose up -d
	@echo "$(GREEN)Stack started. Dashboard: http://localhost:3000 | API: http://localhost:8000/docs$(NC)"

down: ## Stop all services
	docker-compose down

build: ## Rebuild Docker images
	docker-compose build --no-cache

logs: ## Tail logs from all services
	docker-compose logs -f

logs-backend: ## Tail backend logs only
	docker-compose logs -f backend

simulate: ## Run node + job simulation scripts
	@echo "$(YELLOW)Starting simulation (5 nodes, 20 jobs)...$(NC)"
	cd scripts/simulate && python fake_nodes.py --nodes 5 --interval 5 &
	cd scripts/simulate && python fake_jobs.py --jobs 20 &
	@echo "$(GREEN)Simulation running. Press Ctrl+C to stop.$(NC)"

simulate-spike: ## Trigger a CPU spike for alert testing
	cd scripts/simulate && python load_spike.py --node datanode-2 --cpu 95 --duration 30

db-init: ## Initialize TimescaleDB schema
	docker-compose exec timescaledb psql -U hadoop_monitor -d hadoop_metrics -f /docker-entrypoint-initdb.d/001_init.sql

db-shell: ## Open a psql shell
	docker-compose exec timescaledb psql -U hadoop_monitor -d hadoop_metrics

kafka-topics: ## List Kafka topics
	docker-compose exec kafka kafka-topics --bootstrap-server localhost:9092 --list

test: ## Run all tests
	@echo "$(YELLOW)Running unit tests...$(NC)"
	cd backend && python -m pytest ../tests/unit/ -v --tb=short
	@echo "$(GREEN)Tests complete.$(NC)"

test-integration: ## Run integration tests (requires running stack)
	cd backend && python -m pytest ../tests/integration/ -v --tb=short

install-backend: ## Install backend dependencies
	cd backend && pip install -r requirements.txt

install-frontend: ## Install frontend dependencies
	cd frontend && npm install

install: install-backend install-frontend ## Install all dependencies

clean: ## Remove containers, volumes, and cached data
	docker-compose down -v --remove-orphans
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	cd frontend && rm -rf node_modules build 2>/dev/null || true
