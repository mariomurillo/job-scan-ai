# Plan 16a2. Verificación y cierre del motor (título, raíces, alias, nivel, educación) y versión

Misma naturaleza que 16a: **verificar contra el código real tras el trabajo del otro agente, implementar solo lo que falte**. Los nombres del código mandan (`nlp/titles.py::title_cores`, `norm_tokens`, `checks/search_match.py`, `nlp/matcher.py`, `scoring/rate.py`).

## Lista de verificación
| # | Ítem | Comportamiento exigido |
|---|---|---|
| C1 | Título con alternativas | JD `Senior / Lead Backend Java Engineer` + CV `Senior Backend Java Engineer` → `pass`, `details.match == "exact"` |
| C2 | Título normalizado | CV `Backend Java Engineer` o `Backend Developer` → `warn`, `match == "normalized"` (sin nivel; `developer`/`engineer` equivalentes; `back-end` = `backend`) |
| C3 | Título parcial / ninguno | ≥ 60 % de las palabras de contenido en una línea → `partial`; resto → `fail`/`none` |
| C4 | Limpieza | Se ignoran paréntesis (`(Remote)`, `(m/f/d)`), sufijos tras ` - `, ` \| `, ` @ `, y se expanden `sr`, `jr`, `eng`, `dev`, `mgr` |
| C5 | Puntuación del título | `TITLE_MATCH_SCORES = {"exact":1.0,"normalized":0.8,"partial":0.5,"none":0.0}` en `weights.py`; `rate.py` usa `details.match` y, si falta, `CHECK_SCORES[status]` (reportes guardados) |
| D1 | Raíces: falsos positivos | No coinciden: `integrity`/`integration`, `excel`/`excellent`, `driving`/`driven`/`driver`, `distribution`/`distributed`, `object`/`objective`, `general`/`generate` |
| D2 | Raíces: positivos | Siguen coincidiendo: `managing`/`management`, `analyzed`/`analysis`, `secure`/`security` |
| D3 | Productos | Alias de un token de marca o producto (`Excel`, `Go`) no admiten coincidencia por raíz |
| D4 | Soft skills | Las soft skills extraídas del JD se recortan a la frase de la taxonomía (sin arrastrar palabras vecinas) y no se duplican |
| D5 | Alias | `GitHub`/`GitLab` no cuentan como `Git` por alias (esa relación pasa a ser una **implicación**, 16b3); existen como canónicos `hibernate`, `jpa`, `rest api` (alias `rest apis`, `restful`), `debugging` |
| D6 | Nivel | `recruiter.job_level_match` avisa (`warn`, `overqualified: true`) cuando el CV muestra un nivel superior al del JD, sin penalizar el match rate |

Nota D5: si el otro agente añadió `GitHub` como alias de `git`, se revierte a canónicos separados y la relación se expresa en `implications.json`; un alias afirma identidad, y GitHub no es Git.

## F. Bug: componente `education` en 0 (no cubierto por ningún plan anterior)
Síntoma (escaneo real): componente `education` con puntuación 0 aunque el CV tenía sección `EDUCATION` y el JD no pedía formación o lo hacía de forma ambigua.

Investigar (reproducir con un fixture sintético antes de tocar código):
1. `nlp/education.py::detect_education` sobre el JD: falsos positivos de nivel (`MS` de `MS Office`, `BA` de Business Analyst, `Master` en `Scrum Master`, `master data`, `master branch`).
2. `checks/search_match.py::_resume_level`: grados no reconocidos en el CV (`B.Sc. in ...`, `Bachelor of Engineering`, `Engineer's degree`, `Systems Engineer` como título universitario, `Licentiate`, `Diploma`).
3. `scoring/rate.py`: hoy solo puntúa si `required_level ∈ ("master","doctorate")`; en el resto marca `applicable=False` con `score=0.0`.
4. Frontend `features/report/ScoreBreakdownPanel.tsx`: que un componente no aplicable se muestre como "Not applicable" y no como `0`.

Comportamiento exigido:
| JD | Componente `education` |
|---|---|
| Sin requisito, o requisito ambiguo (`degree or equivalent experience`, `preferred`, `nice to have`, `a plus`) | `applicable=False`; el check es `info`; el peso se reparte entre los demás; la UI muestra "Not applicable" |
| Requisito claro de nivel `associate`, `bachelor`, `master` o `doctorate` | `applicable=True`; puntuación por nivel: CV ≥ requerido → 1.0; un nivel por debajo → 0.5; dos o más, o sin grado detectado → 0.0 |
`EducationReq` gana el campo `strength: Literal["required","preferred","unclear"]` (por defecto `required`, compatible con reportes guardados); solo `required` puntúa. `EDUCATION_LEVELS` pasa a incluir los cuatro niveles. Tests en `tests/nlp/test_education.py` y `tests/scoring/test_rate_education.py`: cada fila de la tabla, cada falso positivo del punto 1, cada grado del punto 2, y un test de componente del frontend para "Not applicable".

## E. Versión, contratos y golden (conciliación única)
- Antes de tocar nada: leer `ENGINE_VERSION` y el estado de los snapshots. **Un solo salto de versión** para todo el conjunto 16a + 16a2 + trabajo del otro agente: si el otro agente ya lo subió a `1.1.0`, se mantiene `1.1.0` y se regenera golden una vez más al final; si no, se sube aquí. Nunca `1.2.0` por este conjunto.
- `pytest --update-golden` se ejecuta **una sola vez, al final**, con diff revisado a mano; `docs/calibration.md` se actualiza. Cada cambio de puntuación en un caso existente se justifica en el informe (los de `education` son esperados por F).
- `01-contracts.md`: `warnings` `multi_column_layout` y `column_order_uncertain`; `details.match`; `EducationReq.strength`.
- Los reportes guardados no se recalculan; `PATCH /scans/{id}` sigue recalculando con el motor actual.

## Criterios de aceptación
1. Cada ítem C, D y F tiene un test que pasa; informe con tabla ítem → `ya estaba` / `completado` / `implementado`.
2. `ENGINE_VERSION` cambia como máximo una vez respecto a `1.0.0`; un único commit de snapshots golden.
3. Propiedad Hypothesis: una coincidencia `exact` nunca cambia por las guardas de raíz.
4. `make test` verde.

## Casos de prueba
`test_title_match.py`: C1 a C4 más `Sr. Software Eng. (Remote) - Berlin` y `UI/UX Designer`. `test_stem_guard.py`: D1 a D3. `test_soft_skill_trim.py`: D4. `test_aliases.py`: D5. `test_job_level.py`: D6.
