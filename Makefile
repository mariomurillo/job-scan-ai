.PHONY: e2e setup-e2e ci coverage setup dev test lint docker-up docker-down docker-dev logs backup restore reset-data smoke configure-llm check-data check-context
VENV = backend/.venv

setup:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -e "backend[dev]"
	cd frontend && npm ci

setup-e2e:
	cd e2e && npm ci && npx playwright install chromium

dev:
	scripts/dev.sh

test:
	cd backend && .venv/bin/pytest
	cd frontend && npm test

lint:
	python3 scripts/verify_ci.py --pipeline fast --mode local --format text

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
	scripts/verify-stack.sh --isolated

e2e:
	cd e2e && npx playwright test

coverage:
	python3 scripts/verify_ci.py --pipeline backend --mode local --format text
	python3 scripts/verify_ci.py --pipeline frontend --mode local --format text

ci:
	scripts/ci.sh

configure-llm:
	scripts/configure-llm

check-data:
	cd backend && .venv/bin/python ../scripts/check_implications.py

check-context:
	backend/.venv/bin/python scripts/build_context_index.py --check
