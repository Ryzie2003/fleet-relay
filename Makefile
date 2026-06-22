.PHONY: demo down demo-script test lint build reset

demo:
	docker compose up --build -d
	@echo "FleetRelay: http://localhost:8080"
	@echo "API docs:   http://localhost:8000/docs"

down:
	docker compose down

reset:
	curl -fsS -X POST http://localhost:8000/api/demo/reset

demo-script:
	./scripts/demo.sh

test:
	cd backend && python -m pytest
	cd simulator && python -m pytest
	cd frontend && npm test

lint:
	cd backend && ruff check src tests && mypy src
	cd simulator && python -m compileall src
	cd frontend && npm run build

build:
	docker compose build

