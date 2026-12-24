# Plan 06. Checks ATS: searchability, recruiter tips y formato

## Objetivo
Implementar `run_checks(resume, job) -> list[CheckResult]` (`specs/01-contracts.md` secciones 5 y 7) con la lista cerrada de checks de este documento.

## Prerrequisitos
Plan 01. Consume `ParsedDocument` (plan 03) y `JobAnalysis` (plan 04) solo a través de sus esquemas; los tests construyen esos objetos a mano.

## Archivos
```
backend/app/checks/
├── __init__.py        # run_checks + REGISTRY ordenado
├── base.py            # helper make(id, status, message, recommendation, **details)
├── searchability.py
├── recruiter.py
├── formatting.py
├── dates.py           # find_dates(text) -> list[DateHit]
└── data/
    ├── negative_words.json   # clichés: "team player", "hard worker", "detail-oriented", "go-getter", "synergy", "think outside the box", "results-driven", "self-starter", ... (mín. 40)
    ├── action_verbs.json     # "led", "built", "reduced", ... (mín. 80)
    └── safe_fonts.json       # arial, calibri, cambria, garamond, georgia, helvetica, tahoma, times new roman, verdana, trebuchet ms, book antiqua, liberation sans/serif, carlito, dejavu sans
backend/tests/checks/
```

## Reglas generales
- Orden de salida fijo: el de las tablas de abajo.
- Si `resume.layout is None`, no se emite ningún check `formatting.*` y `searchability.file_type` sale como `info`.
- `affects_score` es `true` solo en `searchability.job_title_match` y `searchability.education_match`.
- `title` fijo por check; `message` y `recommendation` en inglés, una frase cada uno; `recommendation` es `null` cuando `status == "pass"`.
- Un check que falla por excepción interna se devuelve como `info` con `message = "Check could not be evaluated."` (nunca se rompe el escaneo).

## Searchability

| id | pass | warn | fail | details |
|---|---|---|---|---|
| `searchability.contact_email` | hay email | | no hay | `emails` |
| `searchability.contact_phone` | hay teléfono | | no hay | `phones` |
| `searchability.contact_address` | `has_address` | no hay | | `address_text` |
| `searchability.summary` | existe sección `summary` con 20+ palabras | existe pero < 20 palabras | no existe | `word_count` |
| `searchability.section_headings` | existen `experience` y `education` | falta una, o hay 2+ secciones `other` | faltan ambas | `found`, `missing`, `nonstandard` |
| `searchability.job_title_match` | ver abajo | ver abajo | ver abajo | `job_title`, `found`, `match` |
| `searchability.date_formatting` | ver abajo | ver abajo | ver abajo | `formats`, `count` |
| `searchability.education_match` | ver abajo | ver abajo | ver abajo | `required_level`, `resume_level` |
| `searchability.file_type` | pdf o docx con `extractable_ratio == 1` y nombre de archivo válido | nombre con caracteres fuera de `[A-Za-z0-9 ._-]` o `extractable_ratio < 1` | | `source_type`, `filename` |

**job_title_match**: si `job.job_title` es `null` → `info` ("No job title was provided or detected."). Normalizar título y CV (minúsculas, tokens del plan 04). `pass` si la secuencia de tokens del título aparece contigua en el CV (`match="exact"`). Si no, quitar modificadores de nivel (`senior, sr, junior, jr, lead, principal, staff, i, ii, iii`) y probar otra vez: si aparece, o si todos los tokens restantes aparecen dentro de una misma línea, `warn` (`match="partial"`). En otro caso `fail` (`match="none"`).

**date_formatting** (`dates.py`): solo dentro de la sección `experience` (o todo el texto si no existe). Formatos reconocidos: `MM/YYYY`, `Mon YYYY` (`Jan 2020`, `Sept. 2020`), `Month YYYY`, `YYYY` solo, `MM/YY`, `Mon 'YY`. `pass` si hay al menos una fecha y todas son `MM/YYYY`, `Mon YYYY` o `Month YYYY`. `warn` si alguna es solo año, de 2 dígitos, o hay mezcla de formato numérico y con nombre de mes. `fail` si no hay ninguna fecha.

**education_match**: `resume_level` = mayor nivel detectado con los mismos patrones del plan 04 (importar `detect_education`) dentro de la sección `education` (o todo el texto si no existe). Si `required_level == "none"` → `info` ("The job description does not list an education requirement."). Orden `none < associate < bachelor < master < doctorate`. `pass` si `resume_level >= required_level`; `warn` si está exactamente un nivel por debajo; `fail` en otro caso.

## Recruiter tips (no afectan el match rate)

| id | pass | warn | fail | details |
|---|---|---|---|---|
| `recruiter.measurable_results` | 5+ | 1 a 4 | 0 | `count`, `examples` (máx. 5) |
| `recruiter.word_count` | 400 a 1000 | 250 a 399 o 1001 a 1300 | < 250 o > 1300 | `word_count`, `page_count` |
| `recruiter.resume_tone` | 0 clichés | 1 a 3 | 4+ | `found: [{phrase, count}]` |
| `recruiter.web_presence` | hay `linkedin_url` | hay otra URL pero no LinkedIn | ninguna URL | `urls` |
| `recruiter.job_level_match` | ver abajo | ver abajo | | `required_years`, `resume_years`, `level` |

**measurable_results**: contar líneas de las secciones `experience` y `projects` (o todas si no existen) que contengan una cifra de resultado: `\d+(\.\d+)?\s?%`, moneda (`[$€£]\s?\d` o `\d+\s?(k|m|bn|million|billion)\b`), o un número >= 2 seguido en los 3 tokens siguientes de un sustantivo contable (`users, customers, clients, people, engineers, projects, hours, days, weeks, team, members, countries, stores, accounts, tickets, requests, x`). Se excluyen años (1950 a 2099), teléfonos y líneas de fecha.

**job_level_match**: `resume_years` = suma de rangos de fechas de `experience` (pares `inicio - fin`, con `present|current|now` = año actual), fusionando solapes, redondeada hacia abajo. Si `job.seniority.min_years` es `null` → `info` ("No specific years of experience were found in this job description."). `pass` si `resume_years >= min_years`; `warn` si es menor o si no se pudo calcular (`resume_years = null`).

## Formatting (solo `pdf` y `docx`)

| id | pass | warn | fail | details |
|---|---|---|---|---|
| `formatting.fonts` | todas las fuentes con `char_share >= 0.05` están en `safe_fonts` y hay <= 2 familias | 3+ familias, o alguna no estándar | | `fonts` |
| `formatting.font_size` | la fuente dominante mide de 10 a 12 pt | 9 a 9.9 o 12.1 a 14 | < 9 o > 14 | `dominant_size` |
| `formatting.tables` | `table_count == 0` | 1+ | | `table_count` |
| `formatting.columns` | `column_count == 1` | 2+ | | `column_count` |
| `formatting.images` | `image_count == 0` | 1+ | | `image_count` |
| `formatting.header_footer` | sin contacto en encabezado/pie y sin cuadros de texto | texto en encabezado/pie, o `has_text_boxes` | `contact_in_header_footer` | flags |
| `formatting.page_count` | 1 o 2 | 3 | 4+ | `page_count` |

Nombres de fuente: comparar en minúscula tras quitar sufijos `-bold`, `-italic`, `mt`, `ps`, `,bold` y separar CamelCase (`TimesNewRomanPSMT` → `times new roman`). `"default"` cuenta como segura.

## Criterios de aceptación
1. CV pegado como texto: 14 checks (9 searchability + 5 recruiter), ninguno `formatting.*`. Archivo: 21.
2. Ids únicos y exactamente los de este documento; cada `CheckResult` valida contra el esquema.
3. `run_checks` no lanza con `sections == []`, `job.skills == []` ni texto vacío de secciones.
4. Menos de 50 ms para un CV de 1 000 palabras.

## Casos de prueba
- Título: JD "Senior Data Analyst"; CV con "Senior Data Analyst" → `pass`; con "Data Analyst" → `warn`; con "Analyst of data pipelines" en una línea → `warn`; sin nada → `fail`; `job_title=None` → `info`.
- Fechas: "Jan 2020 - Mar 2022" → `pass`; "2020 - 2022" → `warn`; "01/2020 - Mar 2022" → `warn`; sin fechas → `fail`.
- Educación: requerido `master`, CV "B.S. in Physics" → `warn`; CV sin grados → `fail`; CV "PhD" → `pass`; requerido `none` → `info`.
- Resultados medibles: "Reduced costs by 15%", "Managed a team of 8 engineers", "Saved $20k" cuentan; "Graduated in 2019" y "+1 555 010 2030" no.
- Conteo de palabras: 399 → `warn`, 400 → `pass`, 1000 → `pass`, 1301 → `fail`.
- Tono: "team player" 2 veces y "hard worker" 1 → `warn` con conteos.
- Años: "Jan 2015 - Dec 2018" y "Jun 2018 - Present" → fusiona solape; con año actual fijado por `monkeypatch`.
- Fuentes: `ArialMT` 100 % → `pass`; `ComicSansMS` 30 % → `warn`.
- Encabezado: `contact_in_header_footer=True` → `fail`.
- Robustez: check que lanza (monkeypatch) → `info`, los demás siguen.
