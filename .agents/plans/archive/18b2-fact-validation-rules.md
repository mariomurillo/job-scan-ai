# Plan 18b2. Validación del dato: experiencia obligatoria, skills de IA y solapes

## Objetivo
`validate_fact` aplica las reglas nuevas del plan 18 usando `allowed_targets` (18b). Aquí se invierten dos reglas de 16c2.

## Depende de
18a, 18b (mismo agente que 18b). Sigue 18c.

## Archivos
```
backend/app/rewrite/user_facts.py           # (editar) validate_fact, _check_statement
backend/app/rewrite/fact_skills.py          # (nuevo) mentions(), other_missing_skills()
backend/app/services/rewrite_facts.py       # (editar) pasar job a validate_fact (hoy `_job`, línea 29)
backend/app/services/rewrite_service.py     # (editar, mínimo) _copied_facts pasa job (lo completa 18c)
backend/tests/rewrite/test_user_facts.py, test_user_facts_engine.py, test_user_facts_properties.py  # (editar)
backend/tests/rewrite/test_fact_rules_18.py, test_fact_overlap.py   # (nuevos)
backend/tests/api/fact_api_helpers.py, test_rewrite_facts_api.py, test_rewrite_facts_more.py  # (editar)
```

## Firma
```python
def validate_fact(inp, base, model, job, existing, now, limit=DEFAULT_MAX_FACTS) -> UserFact
```
`job: JobAnalysis` es nuevo y obligatorio (posicional tras `model`). Actualizar las 3 llamadas (`rewrite_facts.py:30`, `rewrite_service.py:191`, tests).

## Orden de evaluación (el primer fallo gana)
| # | Regla | Error | `field` | `details` |
|---|---|---|---|---|
| 1 | `attested` es `True` | `422 fact_not_attested` | `attested` | |
| 2 | ya hay un dato con ese `canonical` | `409 fact_duplicate` | `canonical` | |
| 3 | `allowed_targets(...)` no vacío | `422 fact_unknown_skill` | `canonical` | |
| 4 | `target` en `allowed_targets`; si no y falta la sección de skills | `422 fact_no_skills_section` | `target` | `{"allowed": [...]}` |
| 5 | `target` en `allowed_targets` (resto: soft como `skills`) | `422 fact_target_not_allowed` | `target` | `{"allowed": [...]}` |
| 6 | `entry_ids` no vacío | `422 fact_entry_required` | `entry_ids` | |
| 7 | como mucho 3, sin repetidos, exactamente 1 si `bullet` | `422 fact_entry_count` | `entry_ids` | `{"max": 3}` o `{"max": 1}` |
| 8 | cada id está en `model.experience` (no vale educación ni proyectos) | `404 entry_not_found` | `entry_ids` | `{"entry_id": id}` |
| 9 | `bullet` con `statement` vacío, o `skills` con `statement` no nulo | `422 validation_error` | `statement` | |
| 10 | reglas del `statement` (abajo), solo `bullet` | varios | `statement` | |
| 11 | `len(existing) < limit` | `422 fact_limit` | | `{"current", "hard_max"}` (igual que hoy) |
Cambios frente a 16c2, a propósito: (a) `skills` con experiencia era `validation_error` y ahora es obligatorio; (b) duplicado pasa de la clave (`canonical`, `target`, `entry_id`) a **un dato por skill**. Los duplicados antiguos se conservan al cargar (18a); solo se impide crear nuevos.
`entry_ids` se guarda en el orden recibido. `statement` se guarda con `strip()`.
Al construir: `display = job_skill(job, canonical).display`, `entry_fps` como en 18a, `needs_entry = False`.

## Reglas del `statement` (`_check_statement(st, skill, job, model)`)
Mismo orden que hoy, con estas sustituciones:
1. `fact_without_keyword`: `mentions(st, skill)` debe ser verdadero. `mentions` = algún nombre de `{skill.display, *skill.aliases}` aparece con `spans()` de `llm/merge.py` (límites `(?<!\w)`/`(?!\w)`, sin distinguir mayúsculas), **o** (solo taxonomía) el matcher lo da como `exact`, igual que hoy. Confirmar `JPA/Hibernate` exige el compuesto: `JPA` solo no vale.
2. `fact_not_allowed`: sin cambio (fechas, grados, contacto).
3. `fact_extra_skill`: `other_missing_skills(st, skill, job, model)` no vacío; `details={"skills": [...display ordenados]}`.
4. `fact_new_entity`: igual que hoy, pero `own` suma `vocab_stems` del `display` y alias del `JobSkill` (hoy `_alias_stems` solo conoce la taxonomía y rechazaría un nombre propio de IA).
5. `fact_format`, `fact_language`: sin cambio.

### `other_missing_skills` (conjunto y solape)
Candidatos = unión de:
- `JobSkill` del `job` con `category in ("hard", "soft")`, `canonical != skill.canonical` y `canonical not in model.facts.skills`. **Nunca `other`.**
- skills de la taxonomía que `extract_facts(st).skills` detecta y no están en `model.facts.skills` (regla 16c2, se conserva).
Algoritmo de solape: reunir todos los tramos `(start, end, canonical)` de los candidatos **y** del propio skill en `st`; ordenar por longitud descendente y luego `start`; aceptar un tramo solo si no se solapa con uno ya aceptado. Un candidato cuenta como "otro skill" solo si le queda algún tramo aceptado. Así `optimization` dentro de `query optimization` no cuenta, y `Hibernate` dentro de `JPA/Hibernate` tampoco.
Nota a documentar (R7): esta comprobación es literal; el score usa raíces (`nlp/job.py`). Son reglas distintas a propósito: la validación es más estricta que el score.

## Migración de tests existentes
- Tests que afirman `validation_error` para `skills` con `entry_id`: invertir (ahora válido) y añadir el caso `skills` sin experiencia → `fact_entry_required`.
- Helpers `skills()` / `fin(target="skills")`: añadir `entry_ids=[EID]`.
- Tests de duplicado por clave triple: reescribir a "segundo dato del mismo canónico → 409".
- `test_user_facts.py:109` (límite): generar 10 datos con canónicos distintos sintéticos vía `model_copy`.

## Tests nuevos
Una prueba por fila de la tabla y una del orden (cuerpo que falla 1, 3 y 6 devuelve la 1). Además:
- skill de IA: `bullet` válido; `skills` válido; frase sin el skill; frase con el compuesto partido.
- solapes: `query optimization` vs `optimization`; `JPA/Hibernate` vs `Hibernate`; `code-quality practices` con guion.
- otro skill de IA en minúsculas dentro de la frase → `fact_extra_skill`; palabra `other` del JD en la frase → aceptada.
- nombre propio del skill de IA (`Claude Code` sintético: usar `Acme Flow`) no dispara `fact_new_entity`; otro nombre propio sí.
- fuzz de `entry_ids`: `[]`, 4, repetidos, id de educación, `""`, 1 000 ids, cadenas de 10 kB: siempre `AppError`, nunca excepción.
- soft con `skills` → `fact_target_not_allowed`; hard sin sección de skills → `fact_no_skills_section`.
- propiedad: todo `UserFact` devuelto tiene `1 <= len(entry_ids) <= 3`, `len(entry_fps) == len(entry_ids)` y `display` no vacío.

## Criterios de aceptación
1. No se puede crear un dato sin experiencia por ninguna vía.
2. Los 9 skills confirmables del fixture de 18b se pueden añadir; los 3 `other` dan `fact_unknown_skill`.
3. `make ci` pasa.

## Privacidad, versión
Los mensajes de error no incluyen el `statement`; `details.token`/`details.skills` ya existían. `ENGINE_VERSION` y goldens: sin cambio.

## Fuera de alcance
Inserción y verificador (18c); strings de los errores nuevos (18e).
