.PHONY: e2e ci coverage setup dev test lint docker-up docker-down docker-dev logs backup restore reset-data smoke configure-llm check-data check-context
VENV = backend/.venv
setup:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -e "backend[dev]"
	cd frontend && npm ci
dev:
	scripts/dev.sh
test:
	cd backend && .venv/bin/pytest
	cd frontend && npm test
lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/mypy app
	cd frontend && npm run lint && npm run typecheck
docker-up:
	docker compose up --build -d
docker-down:
	docker compose down
docker-dev:
	docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
logs:
	docker compose logs -f
backup:
	scripts/backup.sh
restore:
	@test -n "$(FILE)" || { echo "Usage: make restore FILE=backups/<file>.tar.gz"; exit 1; }
	scripts/restore.sh "$(FILE)"
reset-data:
	scripts/reset-data.sh
smoke:
	scripts/smoke.sh
e2e:
	cd e2e && npm ci && npx playwright install chromium && npx playwright test
coverage:
	cd backend && .venv/bin/pytest --cov=app --cov-report=term --cov-report=json:coverage.json
	backend/.venv/bin/python scripts/check_backend_coverage.py
	cd frontend && npm run test:coverage
ci:
	scripts/ci.sh
configure-llm:
	scripts/configure-llm

check-data:
	cd backend && .venv/bin/python ../scripts/check_implications.py > /dev/null

check-context:
	backend/.venv/bin/python scripts/build_context_index.py --check
