.PHONY: setup up down build logs test format lint

setup:
	cp .env.example .env
	mkdir -p backend/data backend/sessions
	touch backend/data/.gitkeep backend/sessions/.gitkeep

up: setup
	docker-compose up -d

down:
	docker-compose down

build:
	docker-compose build

logs:
	docker-compose logs -f

test:
	cd backend && pytest tests/
	python -m unittest discover -s frontend/tests -v

format:
	cd backend && ruff format app/ tests/
	cd frontend && ruff format .

lint:
	cd backend && ruff check app/ tests/ && mypy app/
	cd frontend && ruff check .
