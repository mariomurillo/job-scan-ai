# 01. Contratos de datos e interfaces entre planes

Fuente única de verdad de los tipos compartidos. Los modelos Pydantic viven en `backend/app/schemas/` (los crea el plan 01). Los tipos TypeScript equivalentes viven en `frontend/src/api/types.ts` (plan 07) con los mismos nombres de campo (`snake_case`, sin transformar). Los contratos HTTP están en `plans/02-backend-api-data-model.md`.

Convenciones: ids son UUID v4 en texto; fechas ISO 8601 UTC (`2026-01-31T12:00:00Z`); los offsets de texto son índices de carácter sobre `ParsedDocument.text` o sobre el texto del JD normalizado.

## 1. Enums

```python
SourceType     = Literal["pdf", "docx", "text"]
SkillCategory  = Literal["hard", "soft", "other"]
CheckStatus    = Literal["pass", "warn", "fail", "info"]
CheckGroup     = Literal["searchability", "recruiter", "formatting"]
ScoreBand      = Literal["low", "medium", "high"]          # <50, 50-74, >=75
SectionKind    = Literal["contact", "summary", "experience", "education",
                         "skills", "projects", "certifications", "other"]
DegreeLevel    = Literal["none", "associate", "bachelor", "master", "doctorate"]
SeniorityLevel = Literal["intern", "junior", "mid", "senior", "lead", "manager",
                         "director", "executive", "unknown"]
AppStatus      = Literal["saved", "applied", "interviewing", "offer", "rejected"]
```

## 2. ParsedDocument (salida del plan 03)

```json
{
  "source_type": "pdf",
  "filename": "jane_doe_resume.pdf",
  "text": "Jane Doe\njane@example.com | +1 555 010 2030\n\nSUMMARY\n...",
  "page_count": 2,
  "word_count": 612,
  "sections": [
    {"kind": "contact", "heading": null, "start": 0, "end": 44},
    {"kind": "summary", "heading": "SUMMARY", "start": 46, "end": 310},
    {"kind": "experience", "heading": "Work Experience", "start": 312, "end": 2100}
  ],
  "contact": {
    "emails": ["jane@example.com"],
    "phones": ["+1 555 010 2030"],
    "urls": ["https://linkedin.com/in/janedoe"],
    "linkedin_url": "https://linkedin.com/in/janedoe",
    "has_address": true,
    "address_text": "Austin, TX"
  },
  "layout": {
    "fonts": [{"name": "Calibri", "size": 11.0, "char_share": 0.92}],
    "table_count": 0,
    "image_count": 0,
    "column_count": 1,
    "has_header_footer_text": false,
    "contact_in_header_footer": false,
    "has_text_boxes": false,
    "extractable_ratio": 1.0
  },
  "warnings": []
}
```

- `layout` es `null` cuando `source_type == "text"`.
- `sections[].start/end`: rango semiabierto `[start, end)` sobre `text`, incluye el encabezado. Las secciones no se solapan y están ordenadas.
- `warnings`: códigos en texto, p. ej. `"scanned_pdf"`, `"encrypted_pdf"`, `"low_text_density"`.
- `extractable_ratio`: páginas con texto / páginas totales (PDF); `1.0` en DOCX.

## 3. JobAnalysis (salida del plan 04)

```json
{
  "text": "Senior Data Analyst\nWe are looking for ...",
  "job_title": "Senior Data Analyst",
  "job_title_source": "user",
  "company": "Acme",
  "skills": [
    {
      "canonical": "sql",
      "display": "SQL",
      "category": "hard",
      "aliases": ["sql", "structured query language"],
      "jd_count": 4,
      "jd_spans": [[120, 123], [410, 413], [733, 736], [901, 904]],
      "importance": 1.0,
      "in_required_section": true
    },
    {
      "canonical": "communication",
      "display": "Communication",
      "category": "soft",
      "aliases": ["communication", "communication skills", "communicate"],
      "jd_count": 2,
      "jd_spans": [[300, 313], [650, 661]],
      "importance": 0.75,
      "in_required_section": false
    }
  ],
  "education": {"required_level": "master", "evidence": "Master's degree in Statistics", "fields": ["statistics"]},
  "seniority": {"level": "senior", "min_years": 5, "evidence": "5+ years of experience"},
  "warnings": []
}
```

- `job_title_source`: `"user"` (campo del formulario), `"detected"` (heurística) o `"none"`.
- `importance`: real en `[0.5, 1.0]` (fórmula en plan 04).
- `skills` está ordenado por `category` (hard, soft, other) y luego `importance` descendente, luego `canonical` ascendente.

## 4. SkillMatch (salida del plan 05)

```json
{
  "canonical": "sql",
  "display": "SQL",
  "category": "hard",
  "jd_count": 4,
  "resume_count": 2,
  "matched": true,
  "match_type": "exact",
  "resume_spans": [[880, 883], [1502, 1505]],
  "jd_spans": [[120, 123], [410, 413], [733, 736], [901, 904]],
  "importance": 1.0,
  "excluded": false,
  "credit": 1.0
}
```

- `match_type`: `"exact"` (canónico o alias), `"stem"` (coincidencia por raíz), `"none"`.
- `credit`: real en `[0, 1]`, fracción de puntos obtenida por este skill.

## 5. CheckResult (salida del plan 06)

```json
{
  "id": "searchability.job_title_match",
  "group": "searchability",
  "title": "Job title match",
  "status": "fail",
  "message": "The job title \"Senior Data Analyst\" was not found in your resume.",
  "recommendation": "Add the exact job title to your summary or headline.",
  "details": {"job_title": "Senior Data Analyst", "found": false},
  "affects_score": true
}
```

- `id` es estable y es la clave que usa el frontend. Lista cerrada en plan 06.
- `details` es un objeto libre, documentado por check en plan 06.

## 6. ScanReport (lo que persiste el plan 02 y pinta el plan 08)

```json
{
  "id": "5b0c7f0e-3d1b-4a52-9a7e-0f6f6f1d2c11",
  "created_at": "2026-01-31T12:00:00Z",
  "parent_scan_id": null,
  "resume_id": "a1e9...",
  "job_title": "Senior Data Analyst",
  "company": "Acme",
  "status": "saved",
  "match_rate": 62,
  "band": "medium",
  "score_breakdown": {
    "components": [
      {"key": "hard_skills", "weight": 0.50, "score": 0.58, "applicable": true},
      {"key": "job_title",   "weight": 0.15, "score": 0.0,  "applicable": true},
      {"key": "education",   "weight": 0.10, "score": 1.0,  "applicable": true},
      {"key": "soft_skills", "weight": 0.15, "score": 0.75, "applicable": true},
      {"key": "other_keywords", "weight": 0.10, "score": 0.60, "applicable": true}
    ],
    "engine_version": "1.0.0",
    "taxonomy_version": "2026.01"
  },
  "skills": ["<SkillMatch>", "..."],
  "checks": ["<CheckResult>", "..."],
  "group_summary": [
    {"group": "searchability", "total": 9, "issues": 2},
    {"group": "hard_skills", "total": 14, "issues": 6},
    {"group": "soft_skills", "total": 4, "issues": 1},
    {"group": "recruiter", "total": 5, "issues": 1},
    {"group": "formatting", "total": 7, "issues": 0}
  ],
  "resume_text": "Jane Doe\n...",
  "job_text": "Senior Data Analyst\n...",
  "resume_source_type": "pdf",
  "excluded_skills": [],
  "warnings": []
}
```

- `issues`: para grupos de checks, cantidad con `status` en `warn` o `fail`; para skills, cantidad con `matched == false` y `excluded == false`.
- `group_summary` siempre trae los 5 grupos en ese orden; `formatting` trae `total: 0` si el CV fue texto pegado.

## 7. Firmas públicas de las bibliotecas (Python)

```python
# plan 03: backend/app/parsing/__init__.py
def parse_resume(data: bytes | None, filename: str | None, text: str | None) -> ParsedDocument: ...
#   exactamente uno de (data+filename) o text. Lanza ParseError(code, message).

# plan 04: backend/app/nlp/__init__.py
def analyze_job(text: str, job_title: str | None = None, company: str | None = None) -> JobAnalysis: ...
def count_term(text: str, skill: JobSkill) -> list[tuple[int, int]]: ...   # spans en text
def normalize_text(text: str) -> str: ...

# plan 05: backend/app/scoring/__init__.py
def match_skills(job: JobAnalysis, resume: ParsedDocument, excluded: set[str]) -> list[SkillMatch]: ...
def compute_match_rate(skills: list[SkillMatch], checks: list[CheckResult],
                       job: JobAnalysis) -> tuple[int, ScoreBand, ScoreBreakdown]: ...

# plan 06: backend/app/checks/__init__.py
def run_checks(resume: ParsedDocument, job: JobAnalysis) -> list[CheckResult]: ...
```

Las cuatro son funciones puras: sin I/O de red, sin DB, sin estado global mutable (la taxonomía se carga una vez con `functools.lru_cache`).

`ParseError.code` puede ser: `unsupported_type`, `file_too_large`, `empty_document`, `scanned_pdf`, `encrypted_pdf`, `corrupt_file`, `text_too_long`.

## 8. Forma de error HTTP

```json
{"error": {"code": "scanned_pdf", "message": "This PDF has no extractable text.", "field": "resume_file"}}
```

`field` es opcional y vale `resume_file`, `resume_text`, `job_text` u otro nombre de campo del formulario.
