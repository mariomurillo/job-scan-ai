# Plan 14b. Indicador de LLM en el reporte y corrección de exclusiones

## Objetivo
1. Corregir el pendiente del plan 11: los skills añadidos por el LLM no se pueden excluir con `PATCH`, porque `update_scan` valida contra el job previo al LLM.
2. Evitar que cada `PATCH` vuelva a llamar al proveedor (coste, latencia y resultados distintos entre recálculos).
3. Mostrar en el reporte un indicador cuando intervino un LLM.

## Prerrequisitos
13a, 13a2 y 13b (backend); plan 08 (frontend). Independiente de 14a. Las claves viven solo en variables de entorno (13b): este plan no las toca y `llm_json` nunca las contiene.

## Archivos
```
backend/app/db/models.py               # (editar) Scan.llm_json
backend/app/db/session.py              # (editar) _ensure_columns() en init_db
backend/app/services/scan_service.py   # (editar)
backend/tests/api/test_scan_llm_exclusions.py
backend/tests/test_db_upgrade.py
frontend/src/features/report/LlmBadge.tsx
frontend/src/features/report/selectors.ts   # (editar) llmInfo(report)
frontend/src/pages/ReportPage.tsx            # (editar)
frontend/src/strings.ts                      # (editar) report.llm, report.warnings
frontend/src/features/report/__tests__/LlmBadge.test.tsx
```

## Backend

### Decisión: persistir lo extraído por el LLM, no volver a llamarlo
Columna nueva en `scans`:
```sql
ALTER TABLE scans ADD COLUMN llm_json TEXT;   -- NULL si no intervino un LLM
-- contenido: {"provider":"gemini","model":"...","skills":[{"name":"dbt","category":"hard"}]}
```
Se guarda la lista **cruda validada** que devolvió el proveedor (salida de `parse_skills`), no el job fusionado: así `merge_llm_skills` se vuelve a aplicar de forma determinista sobre `analyze_job` y el resultado sigue coherente si cambia la taxonomía. No contiene claves ni texto del CV.

### Migración mínima
`create_all` no añade columnas a tablas existentes. `init_db` llama a `_ensure_columns(engine)`: lee `PRAGMA table_info(scans)` y, si falta `llm_json`, ejecuta el `ALTER TABLE` de arriba. Idempotente, sin Alembic (coherente con el plan 02). Las tablas nuevas de 13b sí las crea `create_all`.

### scan_service
Separar la llamada de red del armado del reporte:
```python
def _extract_llm(job_text: str, llm: ResolvedLlm) -> tuple[LlmRecord | None, list[str]]:
    # devuelve (registro, avisos). Nunca lanza.
    # avisos: ["llm:<provider>"] | ["llm_unavailable"] | ["llm_not_configured"] | []

def _apply_llm(job: JobAnalysis, record: LlmRecord | None, warnings: list[str]) -> JobAnalysis:
    # merge_llm_skills(job, record.skills) si hay registro; añade avisos a job.warnings
```
- El presupuesto que `_extract_llm` pasa a `extract()` es 20,0 s si `llm.is_remote` y 8,0 s si es local (13a, 13c).
- `create_scan`: `resolve()` → `_extract_llm` → `_apply_llm` → `_build_report` (que ya **no** llama a `get_extractor`). Guarda `llm_json`. Se añade `timings["llm"]` a la línea de log del escaneo.
- `update_scan` (recalcular): `analyze_job` → `_apply_llm` con el `llm_json` **guardado** y el aviso `llm:<provider>` reconstruido desde él → validar `excluded` contra los `canonical` del job ya fusionado → `_build_report`. Sin red. Si `llm_json` es NULL se comporta exactamente como hoy.
- Los avisos `llm_unavailable` y `llm_not_configured` se conservan en un recálculo leyendo los `warnings` del `report_json` previo (solo esos dos códigos).
- Con proveedor `none`: `llm_json` NULL, `report_json` byte a byte igual que antes.
- Efecto buscado: cambiar de proveedor en Settings no altera escaneos ya creados; para usar el nuevo proveedor se hace "Rescan".

## Frontend

### selectors.ts
```ts
export function llmInfo(report: ScanReport):
  { state: "used"; provider: string } | { state: "unavailable" } | { state: "not_configured" } | null
```
Derivado solo de `report.warnings` (`llm:<provider>`, `llm_unavailable`, `llm_not_configured`). No cambia el esquema `ScanReport`.

### LlmBadge
- `used`: píldora junto al título de "Hard skills" y "Soft skills": "AI-assisted · Gemini". Con `title`/texto accesible: "Some skills were suggested by an AI model and verified against the job text. Results may differ between scans."
- `unavailable`: aviso de nivel `warn` en la lista de avisos: "AI skill extraction was unavailable; this report uses the built-in engine only." con enlace a `/settings`.
- `not_configured`: "AI skill extraction is selected but not fully set up (missing API key or consent)." con enlace a `/settings`, donde se indica la variable de entorno que falta.
- `ReportPage` hoy pinta `t.warnings[w] ?? w`: los códigos `llm:*` se **filtran** de esa lista genérica (para no mostrar el código crudo) y se representan con `LlmBadge`. Etiquetas de proveedor en `strings.report.llm.providers` (una por id del registro de 13a) con respaldo al id.
- La píldora usa `--color-info` y borde `--color-border`; no depende solo del color (lleva texto).

## Criterios de aceptación
1. Un skill añadido por el LLM se puede excluir con `PATCH excluded_skills` y el `match_rate` se recalcula.
2. Un `PATCH` que recalcula no hace ninguna llamada al proveedor (el `post_json` falso cuenta 1 llamada tras crear y excluir).
3. Tras excluir, el skill del LLM sigue en `skills[]` con `excluded: true` y el aviso `llm:<provider>` se mantiene.
4. Una base creada antes de este plan arranca y obtiene la columna `llm_json` sin perder datos.
5. Con `none`, golden y `report_json` no cambian.
6. El reporte muestra la píldora solo cuando existe `llm:<provider>` y nunca el código crudo.

## Casos de prueba
- `test_exclude_llm_skill_ok`: extractor falso devuelve "dbt"; crear, excluir `dbt` → 200.
- `test_patch_does_not_call_provider`.
- `test_unknown_skill_still_422`: valor que no está ni en taxonomía ni en `llm_json`.
- `test_job_title_patch_keeps_llm_skills`.
- `test_provider_change_does_not_affect_old_scan`.
- `test_db_upgrade_adds_llm_json`: crear la tabla `scans` antigua con SQL directo, llamar a `init_db` dos veces.
- Frontend: `llmInfo` para cada combinación de avisos; `LlmBadge` renderiza etiqueta del proveedor; la lista de avisos no contiene `llm:gemini`.
