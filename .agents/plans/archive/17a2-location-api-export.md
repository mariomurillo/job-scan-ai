# Plan 17a2. Ubicación confirmada: persistencia, API, exportación y privacidad

## Objetivo
Guardar la ubicación de 17a en el borrador, exponerla por la API y llevarla a la línea de contacto del archivo exportado y del re-escaneo.

## Prerrequisitos
17a. Mismo agente que 17a si es posible (comparten `rewrite_service.py`).

## Archivos
```
backend/app/db/models.py                 # (editar) Rewrite.user_location_json
backend/app/db/session.py                # (editar) ALTER TABLE idempotente
backend/app/services/rewrite_store.py    # (editar) Loaded.location, to_out
backend/app/services/rewrite_location.py # (nuevo) set_location, delete_location
backend/app/services/rewrite_service.py  # (editar) propagar user_location en _generate/rebuild/view/decide
backend/app/services/rewrite_export.py, rewrite_apply.py, rewrite_decisions.py  # (editar) propagar
backend/app/rewrite/llm_step.py, redact.py  # (editar) excluir y enmascarar
backend/app/rewrite_api_schemas.py       # (editar) RewriteOut.user_location, location_needed
backend/app/api/rewrites.py              # (editar) rutas /location
backend/tests/api/test_rewrite_location_api.py  backend/tests/test_db_upgrade_rewrites.py (editar)
```

## Persistencia
Columna `rewrites.user_location_json TEXT NOT NULL DEFAULT ''` (cadena vacía = sin ubicación). Migración igual que `max_facts` en `db/session.py`: `ALTER TABLE rewrites ADD COLUMN ...` solo si falta. No hay tabla nueva. Vive solo en el borrador: no se copia al `Resume`, ni al `Scan`, ni a logs. `copy_facts_from` también copia la ubicación del otro borrador (revalidada; si falla, warning `location_dropped`).

## API (prefijo `/api/v1`, mismas protecciones y `_limit` que `/facts`)
| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `PUT /rewrites/{rid}/location` | `UserLocationIn` | `200 RewriteOut` (borrador regenerado con `rebuild`, decisiones conservadas) |
| `DELETE /rewrites/{rid}/location` | | `200 RewriteOut`; `404 not_found` si no había |
`PUT` reemplaza la existente (solo hay una). Borrador `applied` → `409 rewrite_locked`. Borrador desactualizado → `409 rewrite_outdated`. `_guard` debe tratar `PUT` como `PATCH`/`DELETE` (añadirlo a la tupla de métodos).
`RewriteOut` gana:
```python
user_location: UserLocation | None = None
location_needed: bool = False   # True si el escaneo original no encontró dirección y no hay user_location
location_options: list[str] = []  # países admitidos (parsing.contact.COUNTRIES), para el <select> de 17e
```
`rebuild(db, settings, row, facts, location=...)`: firma ampliada; `add_fact`/`delete_fact`/`regenerate` pasan la ubicación guardada.

## Exportación y vista previa
No hay cambio de plantilla: el ítem tiene `role="contact"`, así que `build_layout` lo une a la línea de contacto existente con ` | ` (p. ej. `mail | phone | Bogota, Colombia`). Si el CV no tenía línea de contacto, queda como línea propia bajo el nombre. Va en el **cuerpo**, nunca en encabezado/pie (ATS). `preview_text` lo incluye. TXT, MD, DOCX y PDF lo escriben igual.

## Puntuación y re-escaneo
- El match rate no cambia (la dirección no puntúa): test que compara `after_accepted` con y sin ubicación.
- `Apply` genera el DOCX con la ubicación; el escaneo hijo recalcula `contact_address` con el parser normal → `pass` (garantizado por la validación de 17a). No se toca `checks/`.
- El reporte del escaneo hijo no distingue el origen del dato; la atribución vive en el borrador (`user_location`) y en la confirmación previa (17e).

## Privacidad y seguridad
- `llm_step`/`llm_prompt`: los ítems `op == "user_contact"` no entran en el payload (ya se excluye `role == "contact"`; añadir test explícito). `redact.py`: enmascarar además `location_text(loc)` y `loc.city` si aparecieran en cualquier texto enviado.
- Logs: solo `rewrite_id=... location set|deleted`. Nunca el valor.
- El valor no aparece en mensajes de error ni en `details`.
- Mismo `require_local_client`/origen que el resto de rutas que cambian estado.

## Criterios de aceptación
1. `PUT` válido → `user_location` presente, `location_needed=false`, un `Change` `c_location` aceptado, `preview_text` contiene `City, Region` en la línea de contacto.
2. `DELETE` → borrador idéntico (ítems y cambios) al de antes del `PUT`.
3. Exportar DOCX y re-parsearlo → `contact.has_address is True`; exportar sin ubicación → `False`.
4. BD antigua sin la columna arranca y sirve borradores previos (`user_location=null`).
5. Con LLM falso (`e2e/fake-provider`), ninguna petición contiene la ciudad ni la región.

## Casos de prueba
API: PUT válido/ inválido (cada código de 17a), PUT dos veces (reemplaza), DELETE sin ubicación (404), borrador aplicado (409), CV con dirección (409 `location_not_needed`, `location_needed=false`). Adversario: `draft_json` manipulado con un ítem `contact` extra (`"123 Main St"`, `op="user_contact"`) → `GET` devuelve el borrador sin ese ítem o `422 rewrite_failed_verification`; nunca se exporta. Migración: `test_db_upgrade_rewrites.py` con esquema previo.
