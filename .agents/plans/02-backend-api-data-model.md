# Plan 02. API del backend, modelo de datos y orquestación

## Objetivo
Implementar la persistencia en SQLite, los endpoints REST y `scan_service`, que encadena parseo, análisis, matching, checks y puntuación.

## Prerrequisitos
Plan 01. Se programa contra las firmas de `specs/01-contracts.md` sección 7; funciona con los stubs y sin cambios cuando lleguen 03 a 06.

## Archivos
```
backend/app/
├── db/
│   ├── __init__.py
│   ├── session.py        # engine, SessionLocal, get_db(), init_db()
│   └── models.py         # Resume, Scan
├── services/
│   ├── resume_service.py
│   └── scan_service.py
├── api/
│   ├── __init__.py       # api_router (prefix /api/v1)
│   ├── resumes.py
│   ├── scans.py
│   └── meta.py           # health, taxonomy info
└── main.py               # (editar) incluir router, init_db en lifespan
backend/tests/api/
├── test_resumes_api.py
├── test_scans_api.py
└── test_scan_service.py
```

## Modelo de datos (SQLite)

```sql
CREATE TABLE resumes (
  id            TEXT PRIMARY KEY,
  created_at    TEXT NOT NULL,
  name          TEXT NOT NULL,          -- filename o "Pasted resume <fecha>"
  source_type   TEXT NOT NULL,          -- pdf | docx | text
  sha256        TEXT NOT NULL UNIQUE,   -- del archivo o del texto
  file_path     TEXT,                   -- data/uploads/<sha256>.<ext>, NULL si text
  parsed_json   TEXT NOT NULL,          -- ParsedDocument serializado
  word_count    INTEGER NOT NULL
);
CREATE TABLE scans (
  id             TEXT PRIMARY KEY,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  resume_id      TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
  parent_scan_id TEXT REFERENCES scans(id) ON DELETE SET NULL,
  job_title      TEXT,
  company        TEXT,
  job_text       TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'saved',
  match_rate     INTEGER NOT NULL,
  band           TEXT NOT NULL,
  excluded_json  TEXT NOT NULL DEFAULT '[]',
  report_json    TEXT NOT NULL,         -- ScanReport completo
  notes          TEXT
);
CREATE INDEX ix_scans_created_at ON scans(created_at DESC);
```
- `PRAGMA foreign_keys=ON` y `journal_mode=WAL` en cada conexión.
- `init_db()` usa `Base.metadata.create_all`. Sin migraciones en MVP.
- Deduplicación: subir el mismo archivo (mismo `sha256`) devuelve el `Resume` existente.

## scan_service

```python
def create_scan(db, *, resume_id: str, job_text: str, job_title: str | None,
                company: str | None, parent_scan_id: str | None) -> ScanReport:
    resume = load ParsedDocument from resumes.parsed_json
    job_text = normalize_text(job_text)
    job      = analyze_job(job_text, job_title, company)
    return _build_and_save(db, resume, job, excluded=set(), ...)

def _build_report(resume, job, excluded) -> ScanReport:
    skills = match_skills(job, resume, excluded)
    checks = run_checks(resume, job)
    rate, band, breakdown = compute_match_rate(skills, checks, job)
    group_summary = ...   # reglas de specs/01-contracts.md sección 6
    warnings = resume.warnings + job.warnings

def update_exclusions(db, scan_id, excluded: list[str]) -> ScanReport:
    # re-ejecuta analyze_job sobre scans.job_text y _build_report con el nuevo set;
    # conserva id, created_at, status, notes; actualiza updated_at.
```
Reglas:
- `excluded` solo admite `canonical` presentes en `job.skills`; otros valores dan 422 `unknown_skill`.
- `job_title` del reporte: el del formulario si existe; si no, `job.job_title` detectado; si no, `null`.
- Todo dentro de una transacción; si cualquier paso lanza, no se guarda nada.

## Contratos HTTP (prefijo `/api/v1`)

| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `GET /health` | | `200 {"status":"ok","engine_version":"1.0.0"}` |
| `GET /meta` | | `200 {"engine_version","taxonomy_version","limits":{"max_upload_bytes","max_text_chars","min_job_text_chars"}}` |
| `POST /resumes` | `multipart/form-data`: `file` (PDF/DOCX) **o** `text`; `name` opcional | `201 ResumeOut` (o `200` si ya existía por sha256) |
| `GET /resumes` | | `200 {"items":[ResumeOut]}` orden `created_at` desc |
| `GET /resumes/{id}` | | `200 ResumeDetail` (incluye `parsed`) |
| `DELETE /resumes/{id}` | | `204`; borra archivo y escaneos en cascada |
| `POST /scans` | JSON `ScanCreate` | `201 ScanReport` |
| `GET /scans` | query `limit` (1..100, def. 20), `offset`, `status`, `q` | `200 {"items":[ScanSummary],"total":n}` |
| `GET /scans/{id}` | | `200 ScanReport` |
| `PATCH /scans/{id}` | JSON `ScanPatch` | `200 ScanReport` |
| `DELETE /scans/{id}` | | `204` |

```json
// ResumeOut
{"id":"a1e9...","created_at":"2026-01-31T12:00:00Z","name":"jane_doe_resume.pdf",
 "source_type":"pdf","word_count":612,"page_count":2,"warnings":[]}

// ScanCreate
{"resume_id":"a1e9...","job_text":"Senior Data Analyst ...","job_title":"Senior Data Analyst",
 "company":"Acme","parent_scan_id":null}

// ScanPatch (todos opcionales, al menos uno)
{"status":"applied","excluded_skills":["tableau"],"notes":"Sent on Monday",
 "job_title":"Data Analyst","company":"Acme Inc."}

// ScanSummary
{"id":"5b0c...","created_at":"...","job_title":"Senior Data Analyst","company":"Acme",
 "match_rate":62,"band":"medium","status":"saved","resume_id":"a1e9...",
 "resume_name":"jane_doe_resume.pdf","parent_scan_id":null}
```

Validaciones y errores (forma de `specs/01-contracts.md` sección 8):

| Caso | HTTP | `code` | `field` |
|---|---|---|---|
| Ni `file` ni `text`, o ambos | 422 | `validation_error` | `resume_file` |
| Extensión o contenido no PDF/DOCX | 415 | `unsupported_type` | `resume_file` |
| Archivo > `max_upload_bytes` | 413 | `file_too_large` | `resume_file` |
| PDF sin texto | 422 | `scanned_pdf` | `resume_file` |
| PDF cifrado | 422 | `encrypted_pdf` | `resume_file` |
| Archivo corrupto | 422 | `corrupt_file` | `resume_file` |
| Texto del CV < 200 caracteres | 422 | `empty_document` | `resume_text` |
| Texto > `max_text_chars` | 422 | `text_too_long` | `resume_text` o `job_text` |
| `job_text` < `min_job_text_chars` | 422 | `job_text_too_short` | `job_text` |
| Id inexistente | 404 | `not_found` | |
| `status` inválido | 422 | `validation_error` | `status` |

Detalles:
- `PATCH` con `excluded_skills` reemplaza la lista completa y recalcula. Cambiar `job_title` también recalcula (afecta al check de título); `status`, `notes` y `company` no.
- `q` en `GET /scans` filtra con `LIKE` sin distinguir mayúsculas sobre `job_title` y `company`.
- El tipo de archivo se decide por *magic bytes* (`%PDF-`, o ZIP que contiene `word/document.xml`), no por la extensión ni el `Content-Type`.
- El nombre de archivo guardado es `<sha256>.<ext>`; nunca se usa el nombre del cliente como ruta.
- CORS limitado a `settings.cors_origins`. Uvicorn enlaza a `127.0.0.1`.

## Criterios de aceptación
1. Flujo completo con stubs: `POST /resumes` (text) → `POST /scans` → `GET /scans/{id}` devuelve el mismo `ScanReport`, válido contra el esquema.
2. Todos los casos de la tabla de errores responden con el código y forma indicados.
3. Subir dos veces el mismo archivo no crea una segunda fila ni un segundo archivo.
4. Borrar un CV borra su archivo en `data/uploads/` y sus escaneos.
5. `PATCH excluded_skills` cambia `skills[].excluded` y `match_rate` sin cambiar `id` ni `created_at`.
6. OpenAPI (`/docs`) lista todos los endpoints con sus modelos.

## Casos de prueba
Usar `TestClient` con `data_dir` temporal (`tmp_path`) y, donde haga falta, `monkeypatch` de las funciones de biblioteca para devolver valores controlados.
- `test_create_resume_text_ok`, `test_create_resume_both_inputs_422`, `test_create_resume_wrong_magic_415` (un `.pdf` cuyo contenido es texto plano), `test_create_resume_too_large_413`.
- `test_resume_dedup_same_sha`.
- `test_create_scan_ok`, `test_create_scan_short_jd_422`, `test_create_scan_unknown_resume_404`.
- `test_list_scans_pagination_and_filter`: crear 25, pedir `limit=10&offset=20` devuelve 5 y `total=25`; `status=applied` filtra.
- `test_patch_status`, `test_patch_exclusions_recomputes` (con `match_skills` parcheado para respetar `excluded`), `test_patch_unknown_skill_422`.
- `test_delete_resume_cascades`.
- `test_scan_service_is_transactional`: `run_checks` parcheado para lanzar; no queda ninguna fila en `scans`.
