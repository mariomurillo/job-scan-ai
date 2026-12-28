# ResuMatch

Local resume vs job description scanner (Jobscan-like). Specs live in `.agents/`.

## Quick start
```
make setup   # venv, backend deps, npm ci
make dev     # backend :8000 + frontend :5173
make test
make lint
make docker-up
```
Health check: `curl http://127.0.0.1:8000/api/v1/health`.

Requires Python >= 3.11 and Node >= 18.18. If a Python dependency has no wheel for
Python 3.14, use Docker (`python:3.12-slim`) via `make docker-up`.

## Run with Docker
```
cp .env.example .env
docker compose up --build -d      # or: make docker-up
# open http://localhost:5173
```
After source changes, run `docker compose up -d --build --force-recreate --wait`.
Both images contain a copy of the application. Restarting existing containers reuses
that copy. Check `docker compose ps` and `curl -fsS http://127.0.0.1:5173/api/v1/health`
to verify that Nginx can reach the new backend. The bind mount keeps `./data` intact.

Stop with `make docker-down`; follow logs with `make logs`. For hot reload:
`make docker-dev`. Ports are published on `127.0.0.1` only. `make smoke` runs an
end-to-end smoke test against compose.

## Run natively
`make setup` once, then `make dev` (backend `127.0.0.1:8000`, frontend `localhost:5173`).
It refuses to start if either port is busy.

## Where data lives
Everything is stored in `./data` (`jobscan.db` SQLite file and `uploads/`). The default configuration processes scans locally. See the remote AI consent options below. The backend container runs as uid 1000, so
`./data` must be owned by that uid (or set `user: "${UID}:${GID}"` in compose).

## Backups
- `make backup` writes `backups/resumatch-YYYYmmdd-HHMMSS.tar.gz` (uses `sqlite3 .backup`
  if installed; otherwise stop the app first).
- `make restore FILE=backups/<file>.tar.gz` (app must be stopped; the current `data/` is
  saved as `backups/pre-restore-*.tar.gz` first).
- `make reset-data` deletes `./data` after confirmation.

## Environment variables
| Variable | Default | Purpose |
|---|---|---|
| `BACKEND_PORT` | `8000` | Host port for the API (compose) |
| `FRONTEND_PORT` | `5173` | Host port for the UI (compose) |
| `RESUMATCH_LOG_LEVEL` | `INFO` | Backend log level |
| `RESUMATCH_LLM_PROVIDER`, `RESUMATCH_LLM_MODEL`, `RESUMATCH_LLM_URL` | unset | Optional pins; they lock those fields in Settings |
| `RESUMATCH_LLM_REMOTE_CONSENT` | unset | Pre-grants consent for remote providers (`RESUMATCH_LLM_ALLOW_REMOTE` is a deprecated alias) |
| `RESUMATCH_<PROVIDER>_API_KEY`, `RESUMATCH_LLM_*` | unset | LLM keys and optional pins; see below (`make configure-llm`) |
| `RESUMATCH_DATA_DIR` | `../data` (`/data` in Docker) | Data directory |

Logs have one line per request and per-scan stage timings; resume and job text are never logged.

## AI skill extraction (optional)
Off by default; reports are fully deterministic. Full guide: [.agents/docs/llm-providers.md](.agents/docs/llm-providers.md). You choose the provider and model in the
**Settings** page. API keys are never typed in the web UI: they live only in environment
variables (`RESUMATCH_<PROVIDER>_API_KEY`, for example `RESUMATCH_GEMINI_API_KEY`), in a
`.env` file that is gitignored. Until a key is set, Settings shows the provider as "not
configured". A consumer subscription (Gemini Pro, Claude.ai, ChatGPT Plus) does **not**
include API access: create an API key in the provider's console (`scripts/configure-llm
--list` prints the links). Ollama needs no key, only a local Ollama server.

### Set a key, option 1: the CLI
```bash
make configure-llm                 # same as scripts/configure-llm (Python 3, stdlib only)
scripts/configure-llm --status     # which keys are set (never shows values)
scripts/configure-llm --list       # providers and where to get a key
scripts/configure-llm --remove --provider gemini
pass show gemini | scripts/configure-llm --provider gemini --stdin   # automation
```
The key is read with hidden input, never as an argument, never echoed and never stored in
shell history. `.env` is created from `.env.example` if missing, written atomically with mode
`0600`, and other lines are preserved. By default only the key is written; pinning the
active provider or model through the environment is an opt-in prompt because it locks those
fields in Settings.

### Set a key, option 2: manually
```bash
cp .env.example .env && chmod 600 .env
echo 'RESUMATCH_GEMINI_API_KEY=your-key' >> .env   # or edit the file; no quotes or spaces
```

### Apply, rotate, move
- Restart after changing a key: `make dev` (native; it loads `.env`) or
  `docker compose up -d` (Docker). Changing provider or model in Settings needs no restart.
- Rotate by running the CLI again and confirming the replacement, then restart.
- Docker passes `.env` to the container with `env_file` (`required: false` needs Docker
  Compose 2.24 or newer; on older versions upgrade Compose or add an `environment:` entry
  for each key you use). `host.docker.internal` is mapped to the host.
- Ollama on the host, from Docker: set Base URL `http://host.docker.internal:11434` in
  Settings. On Linux, Ollama must listen beyond loopback (`OLLAMA_HOST=0.0.0.0`).
- Honest limit: keys sit in `.env` as plaintext, protected only by file permissions
  (`0600`) and by being gitignored. Anyone with access to your account or disk can read it.
- Backups (`make backup`) never contain keys. After restoring on another machine, enter the
  keys again with `make configure-llm`.
- If the model is unreachable or times out (20 s budget for remote, 8 s for local), the scan
  still succeeds with the warning `llm_unavailable`.

## Improved CV (optional)
From a report, **Generate improved CV** builds a tailored version of your resume that you review
change by change, estimate, export (DOCX, PDF, text, Markdown) and re-scan. The generator groups sections in ATS order
and puts recent jobs first. AI wording is preselected for a ready local model or a remote
provider with prior resume consent. Uncheck it to use the deterministic engine. Only English,
structured resumes are accepted. Details, limits and the residual privacy risk of client or
project names inside bullets: [.agents/docs/resume-generation.md](.agents/docs/resume-generation.md) and
[.agents/docs/llm-providers.md](.agents/docs/llm-providers.md). Env: `RESUMATCH_LLM_RESUME_CONSENT` pre-grants
resume-text consent for env-pinned remote providers. The review answers every warning of the report (words, estimated pages, address): it proposes removable bullet drops and a compact layout, lets you add your city and state or country, and says plainly what it cannot fix without inventing. PDF export needs `pip install -e "backend[pdf]"`.

### Jobs under a non-standard heading
If your current job sits under a heading like `Additional Information`, the generator recognises it
and moves it under Professional Experience in chronological order, lets
you declare skills on it and tells you in the review. Rules, limits and what is not promoted:
[.agents/docs/resume-generation.md](.agents/docs/resume-generation.md). Old drafts ask to be regenerated once.

### Declaring skills you really have
The panel "Missing skills you may have" lets you declare a skill the job asks for and your resume
does not show, choosing the experience(s) it belongs to (up to 3 for the skills list, one for a
bullet; soft skills only as a bullet). The draft stores your original statement.
When AI wording is enabled, copied bullet statements can be sent to the selected provider
after local redaction. Set `options.polish_user_facts=false` to exclude them. Rules, the filter for AI-extracted skills and its
known limits: [.agents/docs/resume-generation.md](.agents/docs/resume-generation.md).

## Testing
```bash
make test        # backend pytest + frontend vitest
make lint        # ruff, mypy, eslint, tsc
make coverage    # backend (thresholds: nlp/checks/scoring 90%, app 85%) + frontend (75%)
make e2e         # Playwright (installs Chromium; starts backend and frontend on 127.0.0.1)
make ci          # everything above plus ruff format --check and the production build
```
- Golden corpus: `backend/tests/golden/` (6 cases). Regenerate exact snapshots after an intended scoring change with `cd backend && .venv/bin/pytest tests/golden --update-golden`; rebuild the PDF/DOCX files with `python tests/golden/build_golden_files.py`.
- Improved-CV corpus (synthetic resumes and jobs only, never real data): `backend/tests/rewrite/corpus/`; no-invention, order, adversarial-AI and leak suites run in the normal `pytest` run.
- Performance tests are skipped by default: `.venv/bin/pytest --perf`.
- E2E against a running stack (e.g. `docker compose up --build`): `cd e2e && E2E_BASE_URL=http://127.0.0.1:5173 npx playwright test`.
- Calibration notes: `.agents/docs/calibration.md`. AI provider guide: `.agents/docs/llm-providers.md`.
- The AI e2e specs use a fake provider on `127.0.0.1:8791` (override with `FAKE_LLM_PORT`) and are skipped when `E2E_BASE_URL` is set.

## Troubleshooting
- Port in use: stop the other process or change `BACKEND_PORT`/`FRONTEND_PORT` in `.env`.
- Permission denied on `data/`: `sudo chown -R 1000:1000 data` or run compose with your uid.
- Scanned (image-only) PDF: no text can be extracted; upload a text-based PDF/DOCX or paste text.
- Python 3.14 without wheels: use Docker.
- Uploads over 5 MB are rejected (nginx returns 413 above 6 MB).

## Manual checks
Ports: `docker compose ps` shows `127.0.0.1:`. Upload limit: a 5 MB file passes through
nginx, a 7 MB one returns 413. SPA reload: open `/history` and `/scans/<id>` and refresh.
