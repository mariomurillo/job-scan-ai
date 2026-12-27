# Plan 17f. Pruebas transversales, e2e y documentación del plan 17

## Objetivo
Cerrar el plan 17 con las pruebas adversarias y de extremo a extremo, comprobar que el motor de escaneo no cambió y documentar el comportamiento.

## Prerrequisitos
17a, 17a2, 17b, 17c, 17c2, 17d, 17d2, 17e.

## Archivos
```
backend/tests/rewrite/test_plan17_adversarial.py   # (nuevo)
backend/tests/rewrite/test_plan17_roundtrip.py     # (nuevo)
backend/tests/integration/test_plan17_apply.py     # (nuevo)
e2e/tests/rewrite-recommendations.spec.ts          # (nuevo)
e2e/tests/a11y.spec.ts, rewrite-helpers.ts         # (editar)
e2e/fixtures/                                      # (nuevo) CV sintético largo sin dirección (datos ficticios)
docs/resume-generation.md                          # (editar) secciones nuevas
README.md                                          # (editar) una línea en la lista de funciones
```
El CV real del usuario (`data/`) **no** se lee ni se copia: todos los fixtures son sintéticos (`synth_resumes.py`).

## Invariantes del motor de escaneo (bloqueantes)
1. `ENGINE_VERSION`, `nlp/data/VERSION` y `implications.json` sin cambios.
2. `make test-golden` (o el test golden existente) pasa **sin regenerar snapshots**: el plan 17 solo toca `rewrite/`, `services/rewrite_*`, `api/rewrites.py`, esquemas de rewrite y dos refactors sin efecto (`COUNTRIES` y `WORDS_IDEAL` como nombres públicos).
3. `test_engine_golden.py` del generador: los snapshots de borradores cuyos CV ya están en rango de palabras y páginas no cambian. Los que cambien por `fit_length=True` por defecto se regeneran **una vez** y el diff se revisa a mano (solo `drop` pendientes nuevos y `c_density`).
4. Borradores guardados antes del plan 17 siguen abriéndose (campos nuevos con valor por defecto) sin marcar `rewrite_outdated`.

## Casos adversarios (`test_plan17_adversarial.py`)
Cada uno manipula un borrador válido y exige que `enforce_draft(complete=True)` revierta el ítem o descarte el borrador, y que exportar/aplicar nunca produzca el texto inyectado.
| Caso | Resultado exigido |
|---|---|
| Ítem `contact` con una dirección que el usuario no dio (`op="user_contact"`, sin `user_location`) | revertido (`user_contact_mismatch`) |
| Ítem `user_contact` con texto distinto del confirmado (añade calle o teléfono) | revertido |
| Dos ítems `user_contact` | uno revertido (`user_contact_duplicate`) |
| Ítem `contact` con `op="keep"` y sin fuente, o con fuente de otro tipo de tramo | `missing_source` / `text_changed` |
| Ubicación colada en una viñeta `rephrase` de origen LLM | `user_fact_reused` |
| Entrada de experiencia completa en `dropped` (título, empresa, fechas) | descartado (`forbidden_drop`) |
| Todas las viñetas de una entrada en `drop` más su cabecera ausente | descartado (`missing_entry`) |
| `education_line` o `cert_line` en `dropped` | descartado (`forbidden_drop`) |
| Entradas en otro orden | descartado (`reordered_entries`) |
| Secciones en otro orden | descartado (`reordered_sections`) |
| `c_density` con `after` manipulado ("6 pt") | cambio rechazado; exporta en `normal` |
| `drop` de una viñeta `user_fact` | la viñeta del usuario permanece o el borrador se descarta; nunca desaparece en silencio |
| `PUT /location` con `city="<script>"`, con saltos de línea, con RTL override, con 1 000 caracteres | 422, sin 500, valor ausente de logs y de la respuesta |

## Ida y vuelta (`test_plan17_roundtrip.py`, `test_plan17_apply.py`)
- Para cada CV sintético: generar, poner ubicación, aceptar todo, exportar DOCX (y PDF si hay `reportlab`), `parse_resume`, `run_checks`: `contact_address=pass`, `word_count` coherente con `length.words_after_accepted` (±0 palabras en TXT; ±2 % en DOCX), checks de `formatting.*` en `pass`.
- `apply`: el escaneo hijo tiene `match_rate` dentro de `DRIFT` de la estimación y su `page_count <= pages.estimated_after_accepted`.
- Propiedad (Hypothesis): ningún token del documento exportado está fuera de {tokens del CV, implicaciones aceptadas, datos del usuario, `location_text`, encabezados estándar}. Reutilizar `noinv_helpers.py` añadiendo la ubicación al conjunto permitido.

## E2E (`rewrite-recommendations.spec.ts`, Playwright)
1. Subir el fixture largo sin dirección, escanear: el reporte muestra los tres avisos.
2. Generar: el panel "Report recommendations" lista Address (Needs your input), Word count y Page count (Proposed).
3. Rellenar ciudad y país, confirmar: Address pasa a Fixed; la vista previa muestra la ubicación.
4. "Show the changes" de Word count resalta las bajas; rechazar una: "Words" sube.
5. Aceptar el resto, exportar DOCX: el diálogo de confirmación nombra la ubicación.
6. Aplicar: el nuevo reporte tiene Address en pass y Page count ≤ 2.
7. Variante con el proveedor LLM falso activado: ninguna petición capturada por `e2e/fake-provider/server.mjs` contiene la ciudad.
8. `a11y.spec.ts`: la página con el panel y el formulario abiertos, sin violaciones.

## Documentación (`docs/resume-generation.md`, en inglés, tono actual)
Secciones nuevas: "What happens to each report recommendation" (tabla resumida de 17d2), "Your location" (qué se pide, por qué solo ciudad y estado/país, dónde se guarda, que nunca va a un proveedor de IA), "Length: words and pages" (qué se puede quitar y qué nunca, que cada baja es rechazable, que las páginas son una estimación y cómo se calcula), y una fila en "Labels" para "Your location" y "Layout".

## Criterios de aceptación
Todos los tests anteriores en verde con `make test` y `make e2e`; cobertura de `rewrite/` no baja; goldens del escaneo intactos; ningún dato personal real en fixtures (grep de correos/teléfonos reales en `e2e/fixtures` y `tests/` como test de higiene existente, si lo hay, ampliado a los fixtures nuevos).
