# Plan 18c. Inserción y verificador que recalcula contra el `job` (R2)

## Objetivo
El texto de un dato del usuario se calcula siempre desde el `JobAnalysis` del escaneo, no desde lo guardado, y el verificador lo comprueba de nuevo. Si algo no cuadra, cierra en fallo.

## Depende de
18a, 18b, 18b2. Sigue 18c2 (mismo agente: comparten `rewrite_service.py`).

## Archivos
```
backend/app/rewrite/user_items.py        # (editar) fact_text(fact, job), add_user_facts(draft, facts, job)
backend/app/rewrite/engine.py            # (editar) pasar job a add_user_facts (línea 88)
backend/app/rewrite/checker.py           # (editar) _user_fact_rules(item, facts, job, model)
backend/tests/rewrite/test_user_facts_engine.py, test_check_failclosed.py, test_checker_properties.py  # (editar)
backend/tests/rewrite/test_fact_checker_18.py, test_fact_properties_18.py   # (nuevos)
```
`enforce.py`, `effective.py`, `rescore.py`, `redact.py`, `render.py`, `fit_pages.py`, `length.py`: **sin cambios** (solo se verifican con tests).

## `user_items.py`
```python
def fact_text(fact: UserFact, job: JobAnalysis | None) -> str | None
def add_user_facts(draft, facts, job) -> ResumeDraft
```
- `bullet` → `fact.statement`. `skills` → `job_skill(job, fact.canonical).display`; `None` si no hay `job` o el skill no está en el JD. Ya no se lee la taxonomía ni `fact.display` (el fallback de 18a se elimina).
- `add_user_facts`: sin cambios de posición (último skill de la lista; última viñeta de `entry_ids[0]`). Se salta el dato si `fact_text` es `None` o `_insert_at` es `None`. El `DraftItem` de un dato `skills` conserva `entry_id=None`; la experiencia vive solo en el `UserFact` y **no se imprime** (decisión cerrada). `Change.keywords=[canonical]`, `decision="accepted"` como hoy.
- Sin datos: devuelve el mismo objeto `draft` (criterio "idéntico al actual").

## `_user_fact_rules` (checker.py:54)
`verify_item` ya recibe `job` y `model`; pasarlos. Devuelve `user_fact_mismatch` salvo que se cumpla TODO:
1. Existe el dato con `id == item.user_fact_id`, `item.origin == "user"`, sin `sources`, sin `implication` (igual que hoy).
2. `job` no es `None` y `skill = job_skill(job, fact.canonical)` existe con `category in ("hard", "soft")`.
3. `safe_display(skill, job)` (18b) es `True`: se recalcula, no se confía en que se validó al crear.
4. `fact.display == skill.display` (lo guardado solo sirve para mostrar; si difiere, falla).
5. `item.role` coincide con `target`; `item.text == fact_text(fact, job)`.
6. `bullet`: `item.entry_id == fact.entry_ids[0]`, esa entrada está en `model.experience` y `mentions(statement, skill)` (18b2).
7. `skills`: `item.entry_id is None`; si `not fact.needs_entry`, `1 <= len(entry_ids) <= 3` y todas en `model.experience`.
8. Para cada par (`entry_ids[k]`, `entry_fps[k]`): `entry_fingerprint(model, id) == fp`. Longitudes distintas → falla. Excepción única: dato antiguo con `entry_fps == []` (18c2 las rellena en el primer `rebuild`).
Cualquier excepción → la captura `enforce_draft` (`verifier_error`, descarta). `user_fact_mismatch` sigue siendo de nivel ítem: `enforce` revierte ese ítem (no se imprime) y el borrador sobrevive.
Caso "el skill ya no está en el JD analizado" (taxonomía cambió, IA no guardada): regla 2 falla → el ítem no se imprime; 18c2 además quita el dato con `fact_dropped`.

## Reglas que ya se cumplen y se fijan con tests (sin tocar código)
- Un dato confirmado no es ancla de implicaciones: `find_evidence` solo mira `model` (el CV), nunca `user_facts`.
- Implicado + confirmado del mismo skill: gana el dato (`engine.py:75-76`, `ex | confirmed`); el implicado no se muestra.
- `redact_for_llm` no envía ítems `origin != "engine"` (`redact.py:101`): ni `statement`, ni `display` de un dato, ni `entry_ids`.
- 17b/17c2 nunca recortan un ítem `user_fact` (plan 17, decisión 2).
- `after_resume_only` (`rescore.py:74-85`) y la reutilización del LLM guardado al aplicar (`rewrite_apply.py`) **ya existen**: no se reimplementan; solo se añade un test con skill de IA.

## Tests
`test_fact_checker_18.py` (fallo cerrado, manipulando a mano borrador o datos tras generarlos):
- `item.text` cambiado; `fact.display` cambiado a otro texto; `display` de IA sustituido por `10 years experience` en el `job`; skill quitado del `job`; categoría cambiada a `other`; `job=None`.
- `entry_fps[0]` alterada; entrada renombrada en el modelo (misma `id`, otra empresa); `entry_ids` con id de otra entrada; listas de distinta longitud; `skills` con 4 entradas; `bullet` con `item.entry_id` distinto.
- En todos: el ítem del usuario no aparece en `render_text` y el resto del borrador sí.
`test_fact_properties_18.py`:
- el texto de un dato nunca aparece en un ítem con `origin != "user"`;
- con N datos (mezcla taxonomía e IA), cada uno aparece exactamente una vez y `render_text` contiene el `display` exacto;
- un dato no cambia `draft.implied` salvo quitar su propio canónico; nunca añade implicados;
- con `fit_length=True` y un CV sintético largo, ningún `drop` apunta a un ítem `user_fact`;
- `redact_for_llm(...)` serializado no contiene ningún `statement` ni el `display` de un skill de IA confirmado;
- quitar todos los datos devuelve un borrador igual (`model_dump`) al generado sin datos.
Editar: `test_user_facts_engine.py` y demás llamadas a `fact_text`/`add_user_facts` con la firma nueva.

## Criterios de aceptación
1. Añadir `JPA/Hibernate` (IA, sintético) como viñeta en `e2` la deja como última viñeta de `e2`, sale de `gaps` y el re-puntuado lo cuenta como `matched`.
2. Añadirlo como `skills` imprime exactamente `JPA/Hibernate` al final de la lista y nada más (ninguna empresa ni fecha junto al skill).
3. Todos los casos de fallo cerrado pasan. `test_engine_golden.py` no cambia. `make ci` pasa.

## Privacidad, versión
Sin logs nuevos. `ENGINE_VERSION` y goldens del escaneo: sin cambio; los goldens del generador no tienen datos del usuario y no cambian.

## Fuera de alcance
Revalidar al regenerar o copiar (18c2); API (18d).
