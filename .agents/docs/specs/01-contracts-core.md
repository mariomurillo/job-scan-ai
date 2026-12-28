---
status: accepted
updated: 2026-12-27
scope: contracts-core
---

# Contratos Core — Dominio, API `/api/v1` y Librería Pura

Fuente de verdad sincronizada con `backend/app/schemas/{common,document,job,match,check,report}.py` y `backend/app/api_schemas.py`.

## Convenciones

- IDs: cadenas **UUID v4**.
- Fechas/horas: **ISO 8601 UTC**.
- Spans: offsets de carácter `[start, end)` sobre `ParsedDocument.text` o sobre el texto normalizado de la JD.
- Nomenclatura: `snake_case`, reflejada en `frontend/src/api/types.ts`.

## Enums (`schemas/common.py`)

| Enum | Rol |
|---|---|
| `SourceType` | Origen del CV (`pdf`, `docx`, `text`) |
| `SkillCategory` | Categoría (`hard`, `soft`, `other`) |
| `CheckStatus` | Estado de check (`pass`, `warn`, `fail`, `info` / equivalente de esquema) |
| `CheckGroup` | Grupo (`searchability`, `recruiter`, `formatting`) |
| `ScoreBand` | Banda (`low`, `medium`, `high`) |
| `SectionKind` | Tipo de sección detectada en el CV |
| `DegreeLevel` | Nivel académico normalizado |
| `SeniorityLevel` | Seniority inferido/requerido |
| `AppStatus` | Estado del escaneo (`saved`, `applied`, `interviewing`, `offer`, `rejected`) |

## Modelos de dominio

### `ParsedDocument` (`schemas/document.py`)
| Campo | Tipo | Notas |
|---|---|---|
| `source_type` | `SourceType` | `pdf`, `docx` o `text` |
| `filename` | `str \| None` | Nombre original si hubo subida |
| `text` | `str` | Texto extraído base para spans `[start, end)` |
| `page_count` | `int` | Páginas detectadas |
| `word_count` | `int` | Conteo de palabras |
| `sections` | `list[Section]` | Secciones detectadas con rangos |
| `contact` | `ContactInfo` | Datos de contacto extraídos |
| `layout` | `LayoutInfo \| None` | `None` cuando `source_type == "text"` |
| `warnings` | `list[str]` | Avisos no fatales del parser |

### `JobAnalysis` (`schemas/job.py`)
| Campo | Tipo | Notas |
|---|---|---|
| `text` | `str` | Texto normalizado de la JD |
| `job_title` | `str \| None` | Puesto detectado |
| `job_title_source` | `str \| None` | Origen de extracción del título |
| `company` | `str \| None` | Empresa detectada |
| `skills` | `list[JobSkill]` | Skills con categoría y evidencia |
| `education` | `EducationReq` | `required_level`, `strength: Literal["required","preferred","unclear"]`, `evidence`, `fields` |
| `seniority` | `SeniorityReq` | Nivel requerido y evidencia |
| `warnings` | `list[str]` | Avisos de análisis |

### `SkillMatch` & `ScoreBreakdown` (`schemas/match.py`)
- `SkillMatch`: coincidencia por skill con conteos y spans de contexto en CV/JD.
- `ScoreBreakdown`:
  - `components: list[ScoreComponent]`
  - `engine_version: Literal["1.1.0"]`
  - `taxonomy_version: str`

### `CheckResult` (`schemas/check.py`)
| Campo | Tipo |
|---|---|
| `id` | `str` |
| `group` | `CheckGroup` |
| `title` | `str` |
| `status` | `CheckStatus` |
| `message` | `str` |
| `recommendation` | `str \| None` |
| `details` | `dict` / estructura de detalle |
| `affects_score` | `bool` |

### `ScanReport` (`schemas/report.py`)
| Campo | Tipo | Notas |
|---|---|---|
| `id` | `str` | UUID v4 |
| `created_at` | `datetime` | ISO 8601 UTC |
| `parent_scan_id` | `str \| None` | Lineage de re-escaneo |
| `resume_id` | `str \| None` | CV asociado |
| `job_title` | `str \| None` | Título efectivo |
| `company` | `str \| None` | Empresa efectiva |
| `status` | `AppStatus` | Estado de postulación |
| `match_rate` | `int` | Rango `0..100` |
| `band` | `ScoreBand` | `low` / `medium` / `high` |
| `score_breakdown` | `ScoreBreakdown` | Componentes y versiones |
| `skills` | `list[SkillMatch]` | Tabla consolidada |
| `checks` | `list[CheckResult]` | Los 21 checks |
| `group_summary` | resumen por `CheckGroup` | Conteos agregados |
| `resume_text` | `str` | Snapshot de texto de CV |
| `job_text` | `str` | Snapshot de texto de JD |
| `resume_source_type` | `SourceType` | Origen del CV |
| `excluded_skills` | `list[str]` | Skills excluidas por el usuario |
| `warnings` | `list[str]` | Avisos combinados |

## Rutas y esquemas HTTP (`/api/v1`, `api_schemas.py`)

### Meta y salud
- `GET /health` → `HealthOut`
- `GET /meta` → `MetaOut` (incluye `LimitsOut` y `LlmMetaOut` opcional)

### Resumes
- `POST /resumes` — Sube archivo PDF/DOCX o texto plano.
- `GET /resumes` → `ResumeList`
- `GET /resumes/{resume_id}` → `ResumeDetail`
- `DELETE /resumes/{resume_id}`

### Scans, historial y mantenimiento
- `POST /scans` (`ScanCreate`) → `ScanReport`
- `GET /scans` → `ScanList`
- `GET /scans/{scan_id}` → `ScanReport`
- `PATCH /scans/{scan_id}` (`ScanPatch`) → actualiza estado/metadatos/exclusiones
- `DELETE /scans/{scan_id}`
- `GET /scans/stats` — Métricas agregadas de historial
- `GET /scans/{scan_id}/lineage` — Árbol de re-escaneos (`parent_scan_id`)
- `POST /maintenance/purge` — Limpieza controlada de datos locales

### Envelope de error HTTP
```json
{
  "error": {
    "code": "string",
    "message": "string",
    "field": "string (opcional)"
  }
}
```

## Firmas de librería Python pura

- `parsing.parse_resume(...) -> ParsedDocument`
- `nlp.analyze_job(...) -> JobAnalysis`
- `nlp.count_term(...) -> int`
- `nlp.normalize_text(...) -> str`
- `scoring.match_skills(...) -> list[SkillMatch]`
- `scoring.compute_match_rate(...) -> tuple[int, ScoreBand, ScoreBreakdown]`
- `checks.run_checks(...) -> list[CheckResult]`

### `ParseError.code`
- Errores tipados emitidos por `parsing.parse_resume` ante archivos no soportados, corruptos, vacíos, cifrados o que exceden los límites (`<= 5 MB` o `<= 50,000` chars).

## Observabilidad y privacidad

- El backend registra eventos operativos locales; el nivel predeterminado es INFO y se configura mediante `RESUMATCH_LOG_LEVEL`. Consultar el [runbook de diagnóstico](../../runbooks/llm-debug.md).
- Las solicitudes reciben un identificador efímero de correlación en `X-Request-ID`. Los logs de acceso utilizan plantillas de ruta y no incluyen parámetros de ruta ni query.
- No registrar contenido de CV o vacantes, prompts, respuestas de IA, hechos, ubicaciones, credenciales, cuerpos ni URLs completas. DEBUG mantiene estas restricciones. El filtro de redacción es una defensa adicional, no un sustituto de limitar los datos registrados.
- Los eventos no deben alterar el consentimiento, el fallback determinista ni la validación fail-closed. Los detalles aún pendientes están en la [spec de seguimiento](../../specs/logging-observability-follow-up-spec.md).
