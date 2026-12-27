# Plan 16e. API y persistencia de borradores

## Objetivo
Exponer el generador por HTTP, guardar los borradores con su procedencia y enlazar el CV generado con el escaneo de origen mediante `parent_scan_id` para poder re-escanearlo y compararlo. La exportación está en `16e2-rewrite-export.md`.

## Prerrequisitos
16b a 16b4 y 16c. Orden con 16d: 16e se implementa primero con `use_llm` rechazado (`409 llm_rewrite_unavailable`) y 16d lo activa al integrarse. Las rutas `/facts` las añade 16c2 sobre este router.

## Archivos
```
backend/app/api/rewrites.py            # router
backend/app/api/__init__.py            # (editar) incluir router antes del de scans
backend/app/api_schemas.py             # (editar) RewriteCreate, RewriteOut, RewritePatch, ...
backend/app/services/rewrite_service.py
backend/app/db/models.py               # (editar) Rewrite, RewriteUserFact
backend/app/security.py                # (reutilizar) RateLimiter, require_local_origin
backend/app/services/history_service.py  # (editar) purge borra borradores huérfanos
backend/tests/api/test_rewrites_api.py
```

## Tablas
```
rewrites
  id TEXT PK                       -- UUID v4
  scan_id TEXT NOT NULL FK scans(id) ON DELETE CASCADE
  resume_id TEXT NOT NULL FK resumes(id) ON DELETE CASCADE
  created_at, updated_at TEXT
  status TEXT                      -- draft | applied
  engine TEXT                      -- deterministic | llm:<provider>
  engine_version TEXT, taxonomy_version TEXT
  source_sha256 TEXT               -- del texto del CV; detecta CV re-parseado
  model_json TEXT                  -- ResumeModel (tramos de origen)
  draft_json TEXT                  -- ResumeDraft (ítems, cambios, decisiones, gaps)
  options_json TEXT, estimate_json TEXT
  implications_version TEXT        -- versión de implications.json usada (16b4)
  applied_scan_id TEXT NULL FK scans(id) ON DELETE SET NULL
  applied_resume_id TEXT NULL FK resumes(id) ON DELETE SET NULL
rewrite_user_facts                 -- definida en 16c2
```
`create_all` crea las tablas nuevas; no hace falta `_ensure_columns` (salvo las columnas de 16d). Índice `ix_rewrites_scan_id`. Máximo 5 borradores por escaneo: al crear el sexto se borra el más antiguo con `status == "draft"`.

## Endpoints (prefijo `/api/v1`)
| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `GET /scans/{id}/rewrite/eligibility` | | `200 {"eligible":bool,"trust":TrustReport,"llm":{"available":bool,"provider":"...","is_remote":bool,"resume_consent":bool}}` |
| `POST /scans/{id}/rewrite` | `RewriteCreate` | `201 RewriteOut` |
| `GET /scans/{id}/rewrites` | | `200 {"items":[RewriteSummary]}` |
| `GET /rewrites/{rid}` | | `200 RewriteOut` |
| `PATCH /rewrites/{rid}` | `RewritePatch` | `200 RewriteOut` |
| `POST /rewrites/{rid}/apply` | `{}` | `201 {"scan_id":"...","resume_id":"...","match_rate":71}` |
| `POST /rewrites/{rid}/export` | `{"format":"docx"}` | archivo (16e2) |
| `POST /rewrites/{rid}/regenerate` | `{}` | `200 RewriteOut` |
| `GET/POST/DELETE /rewrites/{rid}/facts...` | 16c2 | 16c2 |
| `DELETE /rewrites/{rid}` | | `204` |

```json
// RewriteCreate (extra="forbid")
{"options":{"reorder_bullets":true,"compose_summary":true,"align_terms":true,
            "condense":false,"drop_irrelevant":false,"surface_implied":true,"page_size":"A4"},
 "use_llm":false}
// RewriteOut
{"id":"...","scan_id":"...","status":"draft","engine":"deterministic",
 "source":{"text":"<resume text>","spans":[{"id":"s1","start":0,"end":8,"kind":"name"}]},
 "items":[DraftItem], "changes":[Change], "dropped":["s44"], "gaps":[Gap],
 "implied":[ImpliedSkill], "user_facts":[UserFact], "implications_version":"2026.12-1",
 "estimate":ScoreEstimate, "preview_text":"<solo ítems aceptados>",
 "trust":TrustReport, "warnings":["llm_unavailable"], "llm_rejected_edits":0}
// RewritePatch
{"decisions":[{"change_id":"c3","decision":"accepted"}], "accept_all":false, "reject_all":false}
```
- `POST /scans/{id}/rewrite`: carga `Scan` y `Resume.parsed_json`, re-analiza el JD con `analyze_job` + el `llm_json` guardado (misma lógica que `scan_service.update_scan`, **sin** llamar al proveedor para el JD), respeta `excluded_json`. Errores: `404`; `422 rewrite_not_trustworthy` con `details.blockers` (códigos de 16b, incluido `unsupported_language`) si `TrustReport.ok == false`; `409 resume_consent_required`; `409 llm_rewrite_unavailable`; `422 rewrite_failed_verification`.
- `PATCH`: aplica decisiones, recalcula `estimate.after_accepted` y `preview_text`, vuelve a ejecutar `verify_draft` sobre el conjunto aceptado (rechazar una sustitución y aceptar otra puede romper el guard anti relleno; en ese caso `422 decision_conflict` nombrando los `change_id`). **No acepta texto libre**: el usuario decide, no redacta, así el borrador sigue siendo verificable (los datos propios entran solo por el formulario estructurado de 16c2). Rechazar un `Change` `imply` pone su `ImpliedSkill.status` en `rejected` y devuelve el skill a `gaps`. Si `implications_version` del borrador difiere de la versión cargada, `GET` devuelve el borrador con `warnings: ["implications_outdated"]` y `PATCH`, `apply` y `export` responden `409 rewrite_outdated` hasta regenerarlo (`POST /rewrites/{rid}/regenerate`, que conserva decisiones de cambios con id estable y los datos del usuario). `status == "applied"` → `409 rewrite_locked`.
- `apply`: exige que no queden cambios `pending` (`409 review_incomplete`). Genera el DOCX (16e2), llama a `resume_service.create_resume(data=docx_bytes, filename="<nombre original sin extensión>-tailored.docx", ...)` y a `scan_service.create_scan(resume_id=nuevo, job_text/job_title/company del escaneo origen, parent_scan_id=scan_id)`; **no** se llama al proveedor para el JD: se reutiliza `llm_json` del padre (añadir a `create_scan` el parámetro opcional `llm_record`, por defecto `None` = comportamiento actual). Al pasar por `parse_resume` real, el CV generado recibe los checks de formato de verdad, y `GET /scans/{id}/lineage` (plan 09) muestra el antes/después sin cambios en ese endpoint.
- La cifra real de `apply` puede diferir de la estimación en ±2 puntos (la estimación usa texto, el escaneo real usa el DOCX); si difiere más, se registra `estimate_drift` en `warnings` del nuevo escaneo.

## Seguridad y límites
- Router con `require_local_origin`. `POST .../rewrite` y `.../export`: `RateLimiter(10)` por minuto por proceso → `429 rate_limited`; con `use_llm`, además el límite de 5/min de 13c.
- Tope de tamaño: CV > 3000 palabras → `422 resume_too_long_for_rewrite`.
- Logs: solo ids, tiempos, contadores (`changes`, `gaps`, `violations`), `engine` y códigos. Nunca texto del CV, del JD ni del borrador; `_validation_handler` ya no devuelve el valor recibido.
- `report_json` de los escaneos existentes no cambia. `make backup` incluye los borradores (son datos del usuario; sin claves).

## Proveedor `none` y flujos existentes
Ningún endpoint existente cambia de forma ni de comportamiento. `create_scan(..., llm_record=None)` es el camino actual. Test de regresión: los snapshots golden y `test_scans_api.py` pasan sin regenerar.

## Criterios de aceptación
1. Flujo completo: crear → `PATCH accept_all` → `apply` → `GET /scans/{nuevo}/lineage` devuelve 2 elementos con el padre primero.
2. CV no fiable → 422 con códigos, sin fila en `rewrites`.
3. Borrar el escaneo o el CV borra sus borradores (CASCADE); borrar el escaneo aplicado deja `applied_scan_id = NULL`.
4. `apply` con cambios pendientes → 409; segundo `apply` → devuelve el mismo `scan_id` (idempotente).
5. Los logs capturados durante todo el flujo no contienen ninguna línea del CV de prueba (búsqueda de 20 fragmentos).
6. La undécima creación en un minuto → 429.
7. CV en español → `422 rewrite_not_trustworthy` con `unsupported_language`, sin fila en `rewrites`.
8. Borrador creado con otra `implications_version` → `409 rewrite_outdated` en `apply`; tras `regenerate`, funciona y conserva las decisiones.
9. `RewriteOut.implied` incluye la cadena completa (`anchor_spans`, saltos con `why`) de cada skill implicado.
