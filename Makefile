.PHONY: up down test migrate lint

up:
	docker compose up --build -d

down:
	docker compose down

migrate:
	alembic upgrade head

lint:
	ruff check src/ tests/
	mypy src/

test:
	pytest tests/ -v --cov=notevault
