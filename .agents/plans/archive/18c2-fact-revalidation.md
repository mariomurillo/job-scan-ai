# Plan 18c2. Revalidar datos al regenerar y al copiar (R3), `fact_dropped`

## Problema
Los `entry_id` son posicionales (`rewrite/entries.py:132`, `e{n+1}`). `rebuild()` (`rewrite_service.py:404`) reutiliza los datos sin revalidar: si el CV se reparsea distinto, `e2` puede ser otro empleo y una viñeta del usuario quedaría bajo otra empresa. Eso sería un dato inventado.

## Depende de
18a, 18b2, 18c (mismo agente que 18c). Sigue 18d.

## Archivos
```
backend/app/rewrite/fact_revalidate.py       # (nuevo, puro) revalidate_facts
backend/app/services/rewrite_service.py      # (editar) rebuild, _copied_facts
backend/app/services/rewrite_facts.py        # (editar) log de bajas
backend/tests/rewrite/test_fact_revalidate.py            # (nuevo)
backend/tests/api/test_rewrite_facts_regenerate.py       # (nuevo)
backend/tests/api/test_rewrite_facts_more.py             # (editar) copy_facts_from
```

## `revalidate_facts` (puro)
```python
def revalidate_facts(facts: Sequence[UserFact], old: ResumeModel, new: ResumeModel,
                     job: JobAnalysis) -> tuple[list[UserFact], list[str]]   # (conservados, ids descartados)
```
Para cada dato, en orden:
1. `job_skill(job, canonical)` no existe, su categoría es `other`, o `safe_display` falla → descartar.
2. `needs_entry` (antiguo, sin experiencia) → conservar tal cual (decisión cerrada: se conserva, no se copia).
3. Si `entry_fps` está vacío (dato de 16c2): calcularlas con `entry_fingerprint(old, id)`, donde `old` es el modelo GUARDADO con el que se validó (`row.model_json`). Si alguna da `None` → descartar.
4. Para cada par (`id`, `fp`): si `entry_fingerprint(new, id) == fp` → se queda. Si no, buscar en `new.experience` las entradas con esa huella: si hay **exactamente una**, reasignar el `id` a esa (la entrada es la misma y solo cambió de posición); si hay cero o varias → **descartar el dato entero** (también si era una de tres experiencias).
5. Tras reasignar, si quedan `entry_ids` repetidos → descartar.
6. Actualizar `display = skill.display`.
No se revalida aquí el `statement` (ya pasó la validación y el verificador de 18c lo vuelve a mirar). Devuelve copias (`model_copy`); no muta.

## `rebuild` (cubre `regenerate`, `add_fact`, `delete_fact`, `PUT/DELETE /location`)
Antes de `_generate` con datos:
1. Cargar fuente y `job` una vez (`src.load_source`, `src.load_job`; hoy lo hace `_generate`; extraer un helper o llamar a `_generate` sin datos solo si hace falta el modelo nuevo; evitar generar dos veces cuando `new.model_dump_json() == row.model_json` y todos los datos ya tienen huellas: en ese caso solo se aplica el paso 1 y 6).
2. `kept, dropped = revalidate_facts(facts, ld.model, model, job)`.
3. Generar con `kept`. Tras generar, todo dato de `kept` sin ítem `user_fact` vivo en `result.draft.items` (el verificador lo revirtió o no había dónde insertarlo) se quita también de `kept` y se regenera **una sola vez** más sin ellos (sin bucle).
4. `warnings`: un `"fact_dropped"` por cada dato quitado (junto a `llm_edits_dropped`). Se guarda `user_facts_json` solo con los conservados, ya con `entry_fps` y `display` rellenos.
5. Log: `rewrite_id=%s facts_dropped=%d` (sin canónico de los descartados no hace falta; sin `statement`, sin `entry_ids`, sin huellas).
`add_fact`: el dato recién validado pasa por el mismo camino; si resulta descartado en el paso 3, se mantiene el `422 fact_rejected` actual (y no se persiste nada: comprobar antes de `commit`).
Un borrador `applied` nunca llega aquí (`lock_check`).

## `_copied_facts` (`copy_facts_from`)
Firma: añade `job` y el `old_model = store.load(other).model`. Por cada dato del otro borrador:
1. `needs_entry` → no se copia, `fact_dropped`.
2. `revalidate_facts([f], old_model, model, job)`; descartado → `fact_dropped`.
3. `validate_fact(UserFactIn(...), base, model, job, kept, f.created_at, limit)` completo (18b2). Fallo → `fact_dropped`. Esto descarta, al copiar: soft skill antiguo en `skills`, segundo dato del mismo skill, skill que en el JD nuevo no es gap, `display` no seguro.
`display` se recalcula del `job` del escaneo NUEVO (otro JD puede escribir el skill distinto). `id` y `created_at` se conservan como hoy.
Se mantiene `fact_source_mismatch` si el otro borrador es de otro `resume_id`.

## Tests
`test_fact_revalidate.py` (modelos sintéticos construidos con `build_model` sobre texto):
- sin cambios → conserva todo, rellena huellas de un dato 16c2;
- entrada nueva insertada al principio (todo se desplaza) → `entry_ids` reasignados, viñeta bajo la MISMA empresa;
- empresa de la entrada cambiada → descartado; entrada eliminada → descartado;
- dos entradas con huella idéntica y la original movida → descartado (ambiguo);
- dato `skills` con 3 experiencias, una cambia → descartado entero;
- skill quitado del `job`; `display` de IA vuelto peligroso → descartado;
- `needs_entry` → conservado en `rebuild`.
API (`test_rewrite_facts_regenerate.py`): crear borrador con datos, sustituir el archivo del CV sintético por otro con una entrada extra delante (o parchear `src.load_source` con `monkeypatch`), `POST /regenerate` → `200`, `warnings` contiene `fact_dropped` o el dato sigue bajo la misma empresa; nunca bajo otra. `GET /facts` ya no lista el descartado. Segundo `regenerate` no repite el aviso.
`copy_facts_from`: dato válido se copia con huellas; `needs_entry` no; soft-en-skills no; otro JD con otro `display` → `display` nuevo; otro `resume_id` → `422`.

## Criterios de aceptación
1. Propiedad: tras cualquier `rebuild`, para todo ítem `user_fact` de tipo viñeta, la empresa y fechas de su entrada son las que tenía al confirmarse (comparado por huella).
2. Ningún `rebuild` devuelve 500 por datos guardados raros (JSON 16c2, huellas vacías, ids inexistentes).
3. `make ci` pasa.

## Privacidad, versión
Sin texto del CV en logs. `ENGINE_VERSION` y goldens: sin cambio.

## Fuera de alcance
Mostrar el aviso `fact_dropped` (string en 18e). Arreglar el parser (plan 19).
