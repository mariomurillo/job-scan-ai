---
status: accepted
updated: 2026-12-29
scope: contracts-rewrite
---

# Contratos del motor de reescritura (Rewrite)

Sincronizado con `backend/app/schemas/rewrite.py`, `backend/app/rewrite_api_schemas.py`, `backend/app/rewrite/types.py` y `backend/app/api/rewrites.py`.

## Invariantes del generador

- **Determinismo y verificación *fail-closed***: generación 100% determinista por defecto. Toda salida pasa verificación estricta sin invención; si `failed=True`, se descarta el borrador completo con `rewrite_failed_verification`.
- **Solo 3 fuentes permitidas**:
  1. Spans del CV original (`SourceSpan`).
  2. Implicaciones curadas (`implications.json`, fuerza `strong` por defecto, máx. 2 saltos).
  3. Datos atestados explícitamente por el usuario (`UserFact`, `UserLocation`).
  - No existe edición de texto libre: el usuario solo marca cambios como `accepted` o `rejected`.
- **Privacidad**: `UserFact.statement` y `UserLocation` nunca se envían al LLM ni se escriben en logs. `UserFactOut` nunca expone `entry_fps`.
- **Puertas de admisión y formato**:
  - Solo inglés (`REFUSAL_LANGUAGE`) y puerta de confianza (`REFUSAL_TRUST`).
  - Conserva el orden relativo de secciones y entradas del CV original.
  - Exportación en tamaño A4 por defecto: `docx`, `txt`, `md` y `pdf` (requiere extra opcional `reportlab`; devuelve HTTP `501` si no está instalado).
- **Promoción (plan 19)**: los empleos mal ubicados en el parseo se promueven únicamente dentro de `ResumeModel` (sin mutar el CV almacenado): `ExperienceEntry.promoted=True`, identificador `p1..`, `model_version`, `section_overrides` y `promotion_skipped`.

## Modelos de dominio (`schemas/rewrite.py` & `rewrite/types.py`)

### Modelo de entrada, evidencia y puertas

- `ResumeModel`: representación estructurada derivada del CV (`model_version`, `section_overrides`, `promotion_skipped`).
- `SourceSpan`: fragmento trazable del CV original tipado con `SpanKind` (17 valores).
- `ExperienceEntry`: entrada laboral en `ResumeModel`; incluye `promoted: bool`.
- `SourceFacts`: hechos estructurados extraídos del CV original.
- `TrustReport`: evaluación de fiabilidad del parseo para la puerta `REFUSAL_TRUST`.
- `LanguageVerdict`: veredicto de idioma para la puerta `REFUSAL_LANGUAGE`.

### Grafo de implicaciones curadas

- `Implication`: regla curada desde `implications.json` (`strong` por defecto).
- `ImplicationHop`: salto individual dentro de una cadena (máx. 2 saltos).
- `AppliedImplication`: implicación efectivamente aplicada al borrador.
- `Evidence`: vínculo trazable hacia spans o hechos que respaldan un cambio.
- `ImpliedSkill`: habilidad inferida mediante implicaciones curadas.

### Borrador, cambios y verificación

- `ResumeDraft`: borrador compuesto por `DraftItem` y metadatos de trazabilidad.
- `DraftItem`: ítem del borrador con `origin: engine | llm | user`.
- `Change`: propuesta revisable (`accepted` / `rejected`) asociada a una operación `Op`.
- `Op` (12 valores): `keep`, `reorder`, `surface`, `rephrase`, `imply`, `compose_summary`, `condense`, `drop`, `normalize_heading`, `normalize_format`, `user_fact`, `user_contact`.
- `Decision`: decisión binaria del usuario por cambio (`accepted` / `rejected`).
- `Gap`: brecha detectada entre la oferta y el CV.
- `Violation`: incumplimiento reportado por el verificador *fail-closed*.

### Datos atestados por el usuario

- `UserFactIn` (`extra="forbid"`): `canonical`, `target: skills | bullet`, `entry_ids`, `statement`, `attested`, `expected_revision`.
- `UserFact`: `id`, `created_at`, `has_number`, `display`, `entry_fps`, `needs_entry`. El helper `_load_legacy` migra el campo antiguo `entry_id` -> `entry_ids`.
- `UserLocationIn` (`extra="forbid"`): `city`, `region`, `attested`.
- `UserLocation`: ubicación atestada persistida en la reescritura.

### Opciones, resultado y métricas

- `RewriteOptions` / `RewriteResult`: configuración y salida del motor; rechazos tipados `REFUSAL_TRUST`, `REFUSAL_LANGUAGE`, `REFUSAL_VERIFICATION`.
- `ScoreEstimate`: `before`, `after_all`, `after_accepted`, `after_resume_only`, `gained`, `gained_implied`, `still_missing`, `message_code`.
- `LengthInfo`: rango `400..1000` palabras con estado `LengthStatus`.
- `PagesInfo`: `target=2`, `density: normal | compact`, `is_estimate=True`, `PagesStatus`.
- `ReportItem`: `status: fixed | proposed | needs_input | cannot_fix | not_applicable`, `action: location_form | facts_form | review_changes`.

## Esquemas HTTP (`rewrite_api_schemas.py`) y rutas (`/api/v1`)

| Método | Ruta | Payload | Respuesta |
| --- | --- | --- | --- |
| `GET` | `/scans/{scan_id}/rewrite/eligibility` | — | `EligibilityOut` (`eligible`, `trust`, `llm: LlmEligibility`) |
| `POST` | `/scans/{scan_id}/rewrite` | `RewriteCreate` | `RewriteOut` |
| `GET` | `/scans/{scan_id}/rewrites` | — | `RewriteList` (`items: list[RewriteSummary]`) |
| `GET` | `/rewrites/{rid}` | — | `RewriteOut` |
| `PATCH` | `/rewrites/{rid}` | `RewritePatch` (`decisions`, `accept_all`, `reject_all`) | `RewriteOut` |
| `DELETE` | `/rewrites/{rid}` | — | sin cuerpo / confirmación |
| `POST` | `/rewrites/{rid}/regenerate` | — | `RewriteOut` |
| `POST` | `/rewrites/{rid}/apply` | — | `ApplyOut` (`scan_id`, `resume_id`, `match_rate`) |
| `POST` | `/rewrites/{rid}/export` | formato (`docx\|pdf\|md\|txt`) | archivo A4 (`501` en `pdf` si falta `reportlab`) |
| `POST` | `/rewrites/{rid}/facts` | `UserFactIn` | `RewriteOut` |
| `DELETE` | `/rewrites/{rid}/facts/{fid}` | — | `RewriteOut` |
| `PATCH` | `/rewrites/{rid}/facts/limit` | `FactsLimitIn` | `RewriteOut` |
| `POST` | `/rewrites/{rid}/facts/suggest/context-preview` | `FactContextPreviewIn` | `FactContextPreviewOut` |
| `POST` | `/rewrites/{rid}/facts/suggest` | `FactSuggestionIn` | `FactSuggestionOut` (en `422`, `error.details` incluye `verification_reason` y `suggested_notes`) |
| `POST` | `/rewrites/{rid}/facts/suggest-note` | `FactNoteSuggestionIn` | `FactNoteSuggestionOut` (`suggestions`, `source: ai\|template`, `guidance`) |
| `PUT` | `/rewrites/{rid}/location` | `UserLocationIn` | `RewriteOut` |
| `DELETE` | `/rewrites/{rid}/location` | — | `RewriteOut` |

### Nota clave sobre `RewriteOut`

`RewriteOut` concentra el estado completo de revisión para la UI:

- Brechas y hechos: `gaps: list[GapOut]` (`fact_eligible`, `allowed_targets`, `required`), `user_facts: list[UserFactOut]` (sin `entry_fps`), `entry_options: list[EntryOption]`, `facts_limit: FactsLimit`, `unbacked_skills: list[UnbackedSkill]` (auditoría determinista de skills sin respaldo en experiencia).
- Ubicación: `user_location`, `location_needed`, `location_options`.
- Estimaciones y formato: `estimate` (`ScoreEstimate`), `length` (`LengthInfo`), `pages` (`PagesInfo`), `report_items` (`list[ReportItem]`).
- Integridad y diagnóstico: `trust` (`TrustReport`), `warnings`, `llm_rejected_edits`.

## Decisiones vigentes relacionadas

- [16-rewrite-core.md](../../decisions/16-rewrite-core.md): arquitectura base, determinismo y verificación *fail-closed*.
- [17-location-length-pages.md](../../decisions/17-location-length-pages.md): ubicación atestada, longitud y estimación de páginas.
- [18-user-facts.md](../../decisions/18-user-facts.md): hechos atestados, límites y privacidad frente al LLM.
- [19-promotion.md](../../decisions/19-promotion.md): promoción en `ResumeModel` de empleos mal ubicados.
