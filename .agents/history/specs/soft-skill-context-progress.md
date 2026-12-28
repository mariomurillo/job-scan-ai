---
status: archived
archived_at: 2026-12-27
---

# Bitácora de contexto y verificación de habilidades blandas

[Spec](soft-skill-context-and-save-verification-spec.md)

Los cambios previos del flujo de CV están en el árbol de trabajo y ambos servicios corren en Docker. Conservarlos. Si se interrumpe la sesión, revisar los últimos puntos de esta bitácora y `git status --short`. Usar subagentes Luna para continuar las tareas pendientes.

## Reparto y contrato inicial

- **Luna verificación:** preparación compartida de hecho y borrador, verificación sin escritura, guardado atómico, pruebas y diagnóstico del rechazo de Communication.
- **Luna contexto:** contrato API, vista previa redactada, selección de fragmentos, consentimiento, integración con verificación y pruebas API.
- **Luna interfaz:** selección explícita, vista previa, mensajes, Settings y pruebas de frontend.
- **Integración:** Playwright con datos temporales y proveedor simulado, suites, construir y recrear ambos servicios, verificación por el proxy.

El endpoint existente `POST /api/v1/rewrites/{rid}/facts/suggest` mantiene la compatibilidad de nota sola. Para contexto de experiencia se utiliza una vista previa previa al envío con un identificador de revisión. Confirmar el contrato final en las notas de los agentes.

## Avances

### Interfaz (ctx_ui)

- Añadida vista previa de contexto redactado y selección explícita entre nota sola y fragmentos de la experiencia seleccionada. El modo heredado de nota sola conserva la petición compatible. La opción de fragmentos exige vista previa, consentimiento local/remoto vigente si corresponde y confirmación de compartir; cambios en nota, habilidad o experiencia invalidan esa vista.
- La interfaz solo muestra como verificada una respuesta con `verified: true`; guarda su `draft_revision` como `expected_revision`. Si el estado queda obsoleto, conserva la frase y retira la revisión verificada. El texto de rechazo ahora reconoce la nota confirmada como evidencia posible.
- Settings explica el alcance de la nota y la elección separada de fragmentos. Añadido test de preview → consentimiento → sugerencia verificada → guardado con revisión.
- Verificación local: `npm run typecheck`, ESLint de los archivos tocados y `npm run build` pasaron; `npx vitest run src/features/rewrite/__tests__/UserFactForm.test.tsx` pasó (18 pruebas). `npm test` ejecutó 214 pruebas, 199 pasaron y 15 fallaron en `SettingsPage.test.tsx` y `ScanPage.test.tsx` porque `localStorage` está indefinido en este entorno de Vitest; investigar en integración. No se tocó E2E.

### Luna verificación y guardado

- Separé `rewrite_service.prepare_rebuild(...) -> PreparedRebuild` de `rebuild(...)`. La preparación reconstruye, revalida hechos, conserva decisiones y verifica cambios LLM usando una instancia `Rewrite` desacoplada; no modifica la fila ni confirma transacción. `rebuild` aplica el candidato y confirma una vez.
- Contrato compartido: `rewrite_facts.prepare_fact_insertion(db, settings, rid, body: UserFactIn) -> PreparedFactInsertion`, con `.fact`, `.draft_revision`, `.out` (RewriteOut simulado) y `.candidate` interno para el guardado. No persiste ni consume cupo ni cambia hechos/decisiones. El cálculo comprueba la presencia efectiva del hecho tras reconstrucción (incluida una forma `rephrase`).
- `UserFactIn.expected_revision` es opcional. La UI/IA lo manda al guardar una sugerencia verificada; el servicio rechaza una revisión distinta con `rewrite_outdated` (409). El commit además usa CAS por `updated_at`, estado, borrador, hechos, opciones, ubicación y límite, por lo que cambios de la misma franja de tiempo no pisan decisiones concurrentes. El commit escribe una sola vez.
- Prueba sintética del caso reportado: la frase de Communication pasa `validate_fact` pero la reconstrucción la descarta en la comprobación completa (conflicto `keyword_overuse` del borrador). La preparación devuelve `fact_rejected` antes de persistir. Prueba adicional comprueba que la preparación válida no cambia JSON, hechos ni `updated_at`, y que un token viejo se rechaza.
- Verificación ejecutada: `cd backend && RESUMATCH_DATA_DIR=$(mktemp -d /tmp/resumatch-ctx-safe.XXXXXX) .venv/bin/pytest -q tests/api/test_rewrite_facts_api.py` (8 passed); `.venv/bin/ruff check ...` (todos los archivos del cambio pasan); `.venv/bin/mypy app/services/rewrite_facts.py app/services/rewrite_service.py app/schemas/rewrite.py app/rewrite/user_facts.py` (sin errores); `.venv/bin/python -m compileall ...` (pasa). No se usó Docker ni proveedor externo.
- Pendiente: tras integrar el endpoint de sugerencia, conectar su token `draft_revision` al campo `expected_revision` en el POST; ejecutar cada test de API sobre su propia base temporal y correr suite backend.
- Diagnóstico en modo lectura, sin llamadas al proveedor. Las frases literales anteriores se conservan en el borrador. Se reprodujo una variante con «communication skills by communicating» que pasa la validación de la frase y se descarta en la reconstrucción al repetir la habilidad. Es una regresión comprobable, aunque el texto exacto de la respuesta anterior no quedó guardado.
- El E2E de Communication se amplió para usar una nota en español, provocar un primer resultado con la habilidad repetida y comprobar una sola aparición de la frase corregida en la exportación.
- Primera integración en Chrome en puertos temporales: pasaron los dos casos nuevos, incluyendo la reformulación de la habilidad duplicada, el guardado y la exportación, y la previsualización del contexto sin llamada previa al proveedor. La suite frontend en Node 18 pasó 214 pruebas. Ruff/ESLint y typecheck se repiten sobre los cambios finales.

### Cierre de revisión 2026-12-27

- Implementación confirmada. Se corrigió una prueba de integración para interceptar la preparación actual de reconstrucción, se invalidó la vista previa cuando cambia proveedor o consentimiento y se evita reintentar conflictos de estado con el proveedor.
- Verificación final: 30 pruebas focalizadas de backend y 222 de frontend aprobadas, Ruff, mypy, ESLint y TypeScript aprobados. Dos pruebas E2E en Chrome pasaron con proveedor simulado y base temporal. La última suite completa anterior registró 2178 aprobadas y un fallo de prueba actualizado en esta revisión. Las 4 pruebas de rendimiento estaban omitidas y 3 fallos esperados eran preexistentes.
- Docker Compose reconstruido y recreado con ambos servicios saludables y HTTP 200. No se enviaron datos reales al proveedor durante las pruebas.
- Índice de contexto regenerado y comprobado mediante scripts/build_context_index.py --check.
