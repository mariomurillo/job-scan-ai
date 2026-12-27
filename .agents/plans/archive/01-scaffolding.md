# Plan 01. Andamiaje del proyecto y entorno local

## Objetivo
Crear el monorepo, las herramientas, los modelos compartidos y *stubs* para que los planes 02 a 09 arranquen en paralelo sin pisarse.

## Prerrequisitos
Ninguno. Leer `specs/01-contracts.md`.

## Salidas
- Repositorio git inicializado, con backend y frontend que arrancan y pasan un test trivial cada uno.
- Modelos Pydantic de `specs/01-contracts.md` implementados.
- Stubs de `parse_resume`, `analyze_job`, `match_skills`, `compute_match_rate`, `run_checks` con la firma final.
- Docker Compose y `Makefile`.

## Estructura de archivos

```
jobscan-clone/
├── .gitignore                 # data/, node_modules/, .venv/, dist/, __pycache__/, *.db
├── .editorconfig
├── Makefile
├── README.md                  # cómo arrancar (breve)
├── docker-compose.yml
├── data/.gitkeep              # jobscan.db y uploads/ en runtime
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py            # create_app(), CORS, /api/v1/health
│   │   ├── config.py          # Settings (pydantic-settings)
│   │   ├── errors.py          # AppError, ParseError, handlers
│   │   ├── schemas/
│   │   │   ├── __init__.py    # re-exporta todo
│   │   │   ├── common.py      # enums/Literals
│   │   │   ├── document.py    # ParsedDocument, Section, ContactInfo, LayoutInfo, FontUsage
│   │   │   ├── job.py         # JobAnalysis, JobSkill, EducationReq, SeniorityReq
│   │   │   ├── match.py       # SkillMatch, ScoreComponent, ScoreBreakdown
│   │   │   ├── check.py       # CheckResult
│   │   │   └── report.py      # ScanReport, GroupSummary
│   │   ├── parsing/__init__.py   # stub (plan 03)
│   │   ├── nlp/__init__.py       # stub (plan 04)
│   │   ├── scoring/__init__.py   # stub (plan 05)
│   │   ├── checks/__init__.py    # stub (plan 06)
│   │   ├── api/__init__.py       # vacío (plan 02)
│   │   ├── db/__init__.py        # vacío (plan 02)
│   │   └── services/__init__.py  # vacío (plan 02)
│   └── tests/
│       ├── conftest.py
│       ├── fixtures/.gitkeep     # plan 10 y cada plan añaden aquí
│       └── test_health.py
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts         # proxy /api -> http://127.0.0.1:8000
    ├── index.html
    ├── .eslintrc.cjs
    └── src/
        ├── main.tsx
        ├── App.tsx            # placeholder "ResuMatch"
        └── App.test.tsx
```

## Detalles

### backend/pyproject.toml
- `requires-python = ">=3.11"`.
- Dependencias: `fastapi>=0.115`, `uvicorn[standard]`, `pydantic>=2.7`, `pydantic-settings`, `sqlalchemy>=2.0`, `python-multipart`, `pdfplumber`, `python-docx`, `snowballstemmer`.
- Dev: `pytest`, `pytest-cov`, `httpx`, `ruff`, `mypy`, `reportlab` (para generar PDFs de prueba), `hypothesis`.
- Ruff: `line-length = 100`, reglas `E,F,I,B,UP`. Mypy en modo `strict` para `app/`.
- Nota: la máquina de desarrollo tiene Python 3.14. Si alguna dependencia no publica wheel para 3.14, usar la imagen Docker (`python:3.12-slim`) y documentarlo en `README.md`.

### backend/app/config.py
```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RESUMATCH_")
    data_dir: Path = Path("../data")
    db_url: str | None = None            # default: sqlite:///{data_dir}/jobscan.db
    max_upload_bytes: int = 5 * 1024 * 1024
    max_text_chars: int = 50_000
    min_job_text_chars: int = 100
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    llm_provider: str = "none"           # plan 11
```

### backend/app/errors.py
```python
class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, field: str | None = None): ...
class ParseError(AppError): ...          # status por defecto 422
```
`main.py` registra un handler que serializa a la forma de error de `specs/01-contracts.md` sección 8. Los errores de validación de FastAPI (422) se convierten a la misma forma con `code = "validation_error"`.

### Stubs
Cada stub devuelve un valor válido y determinista y lleva el comentario `# STUB: replaced by plan NN`:
- `parse_resume`: si recibe `text`, devuelve `ParsedDocument` con ese texto, `word_count = len(text.split())`, `sections = []`, `layout = None`. Con archivo lanza `ParseError("unsupported_type", ...)`.
- `analyze_job`: `JobAnalysis` con `skills = []`, `education.required_level = "none"`, `seniority.level = "unknown"`.
- `match_skills`: `[]`. `compute_match_rate`: `(0, "low", ScoreBreakdown(components=[], ...))`. `run_checks`: `[]`.

### frontend/package.json
- Node >= 18.18. `vite@^5`, `react@^18`, `react-dom@^18`, `typescript@^5`, `react-router-dom@^6`, `@tanstack/react-query@^5`.
- Dev: `vitest`, `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom`, `eslint`, `@typescript-eslint/*`, `prettier`, `msw@^2`.
- Scripts: `dev`, `build` (`tsc -b && vite build`), `test` (`vitest run`), `lint`, `typecheck`.
- `tsconfig.json`: `strict: true`, `noUncheckedIndexedAccess: true`.

### Makefile (objetivos)
| Objetivo | Acción |
|---|---|
| `make setup` | crea `backend/.venv`, `pip install -e "backend[dev]"`, `npm ci` en `frontend/` |
| `make dev` | uvicorn en `127.0.0.1:8000` con `--reload` y `vite` en `5173`, en paralelo |
| `make test` | `pytest` + `vitest run` |
| `make lint` | `ruff check`, `mypy app`, `eslint`, `tsc --noEmit` |
| `make docker-up` | `docker compose up --build` |

### docker-compose.yml
- Servicio `backend`: build `./backend`, `python:3.12-slim`, puerto `127.0.0.1:8000:8000`, volumen `./data:/data`, `RESUMATCH_DATA_DIR=/data`.
- Servicio `frontend`: build `./frontend`, etapa build con `node:18-alpine`, etapa final `nginx:alpine` sirviendo `dist/` y haciendo proxy de `/api/` a `backend:8000`; puerto `127.0.0.1:5173:80`.
- Sin otros servicios. Sin red externa necesaria en runtime.

## Criterios de aceptación
1. `make setup && make test && make lint` termina sin errores en una máquina limpia.
2. `make dev` y `curl http://127.0.0.1:8000/api/v1/health` devuelve `{"status":"ok","engine_version":"1.0.0"}`.
3. `http://localhost:5173` muestra el placeholder y la petición `/api/v1/health` pasa por el proxy.
4. `from app.schemas import ParsedDocument, JobAnalysis, SkillMatch, CheckResult, ScanReport` funciona, y cada ejemplo JSON de `specs/01-contracts.md` valida con `Model.model_validate`.
5. `docker compose up --build` deja la app usable en `http://localhost:5173`.

## Casos de prueba
- `test_health.py`: GET `/api/v1/health` responde 200 con las claves indicadas.
- `tests/test_schemas.py`: carga los ejemplos JSON de los contratos (copiados a `tests/fixtures/contracts/*.json`) y los valida; comprueba que un `status` inválido falla.
- `tests/test_errors.py`: una ruta de prueba que lanza `AppError("x","y",field="job_text")` responde `{"error":{"code":"x","message":"y","field":"job_text"}}`.
- `App.test.tsx`: renderiza y encuentra el texto "ResuMatch".
