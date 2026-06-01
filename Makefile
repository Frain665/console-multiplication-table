.PHONY: install dev install-dev lint format typecheck test test-cov test-fast clean run run-crawl run-api run-dashboard docker-build docker-up docker-down db-init db-migrate

# === Установка ===
install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

install-all:
	pip install -e ".[all]"

dev: install-dev
	pre-commit install

# === Качество кода ===
lint:
	ruff check src/ tests/

lint-fix:
	ruff check --fix src/ tests/

format:
	ruff format src/ tests/

format-check:
	ruff format --check src/ tests/

typecheck:
	mypy src/

check: lint format-check typecheck

# === Тесты ===
test:
	pytest tests/

test-cov:
	pytest tests/ --cov=src/scraper --cov-report=term --cov-report=html

test-fast:
	pytest tests/ -x -q --no-header -k "not slow"

test-bench:
	pytest tests/ --benchmark-only --benchmark-columns=mean,stddev

test-e2e:
	pytest tests/e2e/ -v --timeout=120

# === Очистка ===
clean:
	rm -rf build/ dist/ *.egg-info/ __pycache__/
	rm -rf .pytest_cache/ .mypy_cache/ .ruff_cache/
	rm -rf htmlcov/ .coverage coverage/
	rm -rf logs/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

clean-all: clean
	rm -rf .venv/

# === Запуск ===
run:
	python -m scraper.ui.cli crawl

run-crawl:
	python -m scraper.ui.cli crawl --config config/settings.yaml

run-dashboard:
	streamlit run src/scraper/ui/dashboard.py

run-api:
	uvicorn src.scraper.ui.dashboard:app --host 0.0.0.0 --port 8000 --reload

# === Docker ===
docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f

# === База данных ===
db-init:
	alembic init alembic

db-migrate:
	alembic revision --autogenerate -m "$(message)"

db-upgrade:
	alembic upgrade head

db-downgrade:
	alembic downgrade -1

# === Redis & Celery ===
redis-start:
	docker run -d --name scraper-redis -p 6379:6379 redis:7-alpine

worker-start:
	celery -A src.scraper.storage.queue worker -l info -c 4

worker-beat:
	celery -A src.scraper.storage.queue beat -l info

flower-start:
	celery -A src.scraper.storage.queue flower --port=5555
