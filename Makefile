.PHONY: setup up down build logs test format lint check

COMPOSE ?= docker compose

setup:
	@test -f .env || cp .env.example .env
	@mkdir -p backend/data backend/data/uploads backend/data/artifacts backend/sessions
	@touch backend/data/.gitkeep backend/sessions/.gitkeep

up: setup
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

build:
	$(COMPOSE) build

logs:
	$(COMPOSE) logs -f

test:
	pytest -q backend/tests frontend/tests

format:
	ruff format backend frontend

lint:
	ruff check backend frontend

check: lint test
