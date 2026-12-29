---
status: archived
archived_at: 2026-12-29
created: 2026-12-28
scope: fullstack
ci_pipelines:
  - backend
  - frontend
  - docs
  - docker-smoke
ci_test_targets:
  - backend/tests/api/test_rewrite_fact_suggestions.py
  - backend/tests/api/test_logging_rewrite_privacy_audit.py
  - backend/tests/api/test_rewrite_facts_privacy.py
  - frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx
requires_docker_smoke: true
---

# Spec: Sugerencia de notas y diagnóstico accionable para soft skills

## Problema y diagnóstico (evidencia en logs y código)

Al agregar una soft skill como bullet en un borrador de rewrite (`POST /api/v1/rewrites/{rid}/facts/suggest`), el usuario frecuentemente recibe HTTP `422` (`llm_suggestion_unsupported`):

> *"The suggestion could not be verified against your note. Try describing one specific action you took. Your text is unchanged."*

### Evidencia en logs locales (`docker compose logs --tail=400 backend`, 2026-12-28)
- Sobre **23 peticiones** a `POST /api/v1/rewrites/{rid}/facts/suggest`:
  - **7 aceptadas** (`200`, `30.4%`) y **16 rechazadas** (`422`, `69.6%`).
  - **0 de 16** rechazos se recuperaron en el segundo intento automático (reintento actual solo añade `Prior wording failed validation code: <reason>.`).
  - Causas registradas en `resumatch.rewrite.suggestions`:
    - `action_or_scope`: presente en intento 1 en **12/16** fallos (motivo final en **8/16**).
    - `entity`: motivo final en **3/16** fallos (todos en intento 2 tras fallar `action_or_scope`).
    - `missing_action`: motivo final en **1/16** fallos (intento 2 tras `action_or_scope`).
    - `validation_failed` / `invalid_statement`: **4/16** fallos.
- Todas las llamadas al proveedor (`openai`) completaron con `outcome=success`; el 100% de los rechazos fueron fallos deterministas del verificador posterior al LLM.

### Caso reproducido: `transparency` + `"work with transparency about my assignations and responsabilities"`
En `backend/app/services/rewrite_fact_suggestions.py`:
1. **`_action_groups(note)` devuelve conjunto vacío**: `"work"` no está en `_ACTION_GROUPS` (su equivalente español `trabaj\w*` sí está en `collaborate`), y el typo `"responsabilities"` no coincide con `responsible` (`responsib\w*`).
2. **Trampas inevitables de validación**:
   - Si el LLM corrige `"responsabilities"` → `"responsibilities"` o usa un verbo de CV (`collaborated`, `communicated`, `maintained`, `reported`), `statement_groups` deja de ser vacío mientras `note_groups` es vacío → rechazo `action_or_scope`.
   - Si el LLM evita verbos agrupados y escribe `"Demonstrated transparency in my work..."`, `demonstrated` se excluye en `framing` y `transparency` se elimina en `_without_skill_terms` → rechazo `missing_action`.
   - Si el LLM inflecciona `"assignations"` → `"assigned"` o usa un participio no cubierto → rechazo `unmatched_wording`.
   - Si el usuario activa `selected_experience` y aprueba la vista previa redactada, el LLM recibe `experience_fragments`, pero `_unsupported_reason` valida únicamente contra `note`; cualquier término capitalizado prestado dispara `entity`.
3. **UX sin salida**: el backend devuelve un `422` opaco sin motivo específico ni guía para reescribir la nota.

---

## Invariantes que se preservan

- **Fail-closed y cero invención**: ninguna afirmación no verificada entra al borrador ni al campo de enunciado final (`#fact-statement`).
- **Atestación explícita del usuario**: las sugerencias de nota son plantillas editables o borradores de nota que rellenan únicamente el campo de nota (`#fact-suggest-context`), nunca `#fact-statement` ni `attested=true`.
- **Privacidad y consentimiento (Decisión 18 y contrato 03)**:
  - Las notas, sugerencias de nota y enunciados **nunca** se escriben en logs (`INFO` ni `DEBUG`).
  - Se respetan los consentimientos existentes (`consent`, `resume_consent`, y aprobación previa de `context-preview` para `selected_experience`).
- **Alcance acotado**: sin cambios de DDL, sin modificar `ENGINE_VERSION` ni goldens de escaneo.

---

## Solución propuesta

### 1. Sugerencia de notas asistida por IA (y fallback determinista)

Añadir capacidad para que la IA (o plantillas deterministas si el LLM no está disponible o excede presupuesto) proponga **2 a 3 sugerencias de nota editables** diseñadas para pasar la validación de `suggest`.

#### Nuevo endpoint: `POST /api/v1/rewrites/{rid}/facts/suggest-note`
- **Entrada (`FactNoteSuggestionIn`)**:
  - `canonical: str` (debe ser soft skill confirmable como `bullet`).
  - `entry_id: str` (validado contra el borrador actual).
  - `draft_note: str | None = None` (opcional, máx. 500 chars; si existe, se redacta PII/empresas con `_safe_note` antes de salir).
  - `failure_reason: str | None = None` (código cerrado opcional tras un rechazo previo: `action_or_scope`, `missing_action`, `entity`, `unmatched_wording`, `quantity`, `date`, `extra_skill`, `invalid_statement`).
- **Salida (`FactNoteSuggestionOut`)**:
  - `suggestions: list[NoteSuggestionItem]` (2–3 opciones), donde cada ítem tiene:
    - `note: str` (nota editable de 20–200 chars, en inglés o español según la nota del usuario, con al menos un verbo de acción concreto reconocido por `_ACTION_GROUPS` y sin inventar métricas, fechas, entidades ni otras skills).
    - `has_placeholders: bool` (indica si contiene marcadores editables como `[project/tasks]` o `[team/stakeholders]` que el usuario debe personalizar).
    - `focus: str` (etiqueta corta de enfoque, p. ej. `"action_and_audience"`, `"clarify_current_note"`).
  - `source: Literal["ai", "template"]`
  - `guidance: str | None` (código o guía breve no sensible cuando viene de `failure_reason`).
- **Reglas anti-invención del prompt de sugerencia de nota**:
  - Si `draft_note` viene vacío: generar plantillas breves y honestas con placeholders explícitos entre corchetes `[...]` adaptadas a la soft skill solicitada (p. ej. para `transparency`: `"Shared regular status updates on [tasks/assignments] and communicated blockers early with [team/stakeholders]"`).
  - Si `draft_note` viene con texto: proponer versiones más concretas basadas estrictamente en la intención de `draft_note` (corrigiendo typos como `responsabilities` → `responsibilities`, sugiriendo un verbo de acción verificable y marcando con `[...]` cualquier detalle que falte, sin inventar hechos, empresas, métricas ni fechas).
  - Cada sugerencia generada por IA debe pasar un chequeo ligero en backend: contiene al menos una acción verificable (`_action_groups` no vacío), no incluye fechas/métricas/entidades nuevas no presentes en `draft_note` (salvo texto dentro de `[...]`), no incluye marcadores de redacción y no excede 240 caracteres. Si todas las salidas del LLM fallan o el proveedor no está disponible, devolver plantillas deterministas seguras (`source="template"`).

#### Recuperación automática en `POST /api/v1/rewrites/{rid}/facts/suggest` (422)
- Cuando `suggest` rechaza por `llm_suggestion_unsupported` o `llm_suggestion_invalid`, enriquecer los detalles de error no sensibles de la respuesta (`details` en `AppError` / payload de error) con:
  - `verification_reason`: código cerrado (`action_or_scope`, `missing_action`, `entity`, `unmatched_wording`, `quantity`, `date`, `degree`, `extra_skill`, `invalid_statement`).
  - `suggested_notes`: hasta 2 sugerencias deterministas (o generadas dentro del presupuesto restante sin bloquear) listas para usar en la UI sin requerir una llamada extra obligatoria.

### 2. Endurecimiento y calibración del verificador en `rewrite_fact_suggestions.py`

Reducir falsos rechazos manteniendo garantía fail-closed:
1. **Paridad bilingüe en `_ACTION_GROUPS`**:
   - Incluir `work\w*` en un grupo de acción apropiado (o `collaborate`/`work_action`) para igualar la cobertura existente de `trabaj\w*`.
   - Revisar verbos frecuentes de soft skills en inglés y español (`share\w*`/`compart\w*`, `updat\w*`/`actualiz\w*`, `clarif\w*`/`aclar\w*`, `document\w*`, `escalat\w*`, `align\w*`/`aline\w*`, `track\w*`/`seguimiento`) asegurando cobertura simétrica EN/ES.
2. **Normalización acotada de typos para grounding de nota**:
   - Antes de evaluar `_action_groups(note)` y `original_words`, aplicar normalización de typos comunes de CV (reutilizando/extendiendo `TYPO_STEM_EQUIVALENTS` de `app.rewrite.hygiene`, incluyendo casos como `responsabilities` → `responsibilities`, `assignations` → `assignments` solo como equivalencia léxica acotada). Nunca aplicar esto a números, fechas ni nombres propios.
3. **Coherencia con `selected_experience`**:
   - Cuando `context_mode == "selected_experience"` y los `bullets` fueron previsualizados y aprobados con `preview_token`, las acciones siguen ancladas estrictamente a `note`, pero los nombres propios/términos técnicos ya presentes en los `bullets` aprobados no deben disparar un falso rechazo `entity`.
   - Además, reforzar el prompt de `selected_experience` para no copiar entidades innecesarias de los fragmentos.
4. **Prompt de reintento accionable**:
   - Reemplazar la línea genérica `Prior wording failed validation code: <reason>.` por instrucciones específicas por código (`action_or_scope`: usar exactamente la acción expresada en la nota sin sustituirla por un verbo más fuerte; `missing_action`: usar el verbo de acción de la nota en pasado/gerundio en lugar de solo "Demonstrated"; `entity`: eliminar nombres propios o palabras capitalizadas ausentes en la nota).
5. **Observabilidad limpia**:
   - Añadir `draft_fact_rejected` y códigos faltantes a `_SAFE_REASONS` en `rewrite_fact_suggestions.py` para evitar que colapsen en `validation_failed`.
   - Registrar `event=note_suggestion operation=rewrite stage=note_suggestion outcome=<attempted|accepted|fallback|rejected|omitted> source=<ai|template> reason=<closed_code>` sin contenido del usuario.

### 3. Experiencia de usuario (`UserFactForm.tsx` y `strings.ts`)

1. **Botón proactivo "Suggest a note"** junto al campo de nota (`#fact-suggest-context`) en el panel de sugerencia de soft skills:
   - Funciona con la nota vacía o con un borrador parcial.
   - Muestra 2–3 tarjetas/chips clicables de notas sugeridas. Al hacer clic en una, rellena `#fact-suggest-context`, enfoca el textarea y resalta si contiene placeholders `[...]` para que el usuario los reemplace con su experiencia real.
   - Si la nota aún contiene placeholders `[...]`, mostrar aviso claro antes de generar el bullet (o bloquear `generateSuggestion` hasta que el usuario reemplace los corchetes).
2. **Mensajes de error específicos por `verification_reason`**:
   - Reemplazar el mensaje genérico único de `llm_suggestion_unsupported` por mensajes específicos en `strings.ts` según `verification_reason` (`action_or_scope`, `missing_action`, `entity`, `unmatched_wording`, `quantity`, `date`, `extra_skill`).
   - En el estado de error `422`, mostrar inmediatamente las notas sugeridas clicables (desde la respuesta de error o con botón para pedir sugerencias a la IA) para que el usuario pueda corregir su nota en un clic y volver a generar.

---

## Criterios de aceptación (comportamiento observable)

1. **Caso `transparency` resuelto**: Al pedir sugerencia para la soft skill `transparency` con la nota `"work with transparency about my assignations and responsabilities"`, el verificador reconoce `work` y la variante ortográfica `responsabilities` sin disparar falsos rechazos por corrección ortográfica básica, o en su defecto ofrece una guía específica y sugerencias de nota válidas.
2. **Sugerencia de nota bajo demanda**: El usuario puede solicitar sugerencias de nota desde `UserFactForm` tanto con la nota vacía como con un borrador escrito; recibe 2–3 notas editables (con placeholders `[...]` si faltan detalles concretos), y al seleccionar una se rellena `#fact-suggest-context` sin modificar `#fact-statement` ni marcar `attested`.
3. **Bloqueo de placeholders sin completar**: Si el usuario intenta generar el bullet final mientras la nota contiene placeholders `[...]` sin editar, la UI solicita reemplazarlos antes de llamar a `suggest`.
4. **Recuperación guiada tras `422`**: Cuando `suggest` rechaza una sugerencia (`llm_suggestion_unsupported`), la respuesta incluye `verification_reason` (código cerrado) y sugerencias de nota accionables; la UI muestra un mensaje adaptado al motivo y opciones clicables para ajustar la nota.
5. **Coherencia de `selected_experience`**: Activar `selected_experience` con vista previa aprobada no incrementa los rechazos `entity` por términos ya presentes en los fragmentos aprobados, manteniendo acciones, números y fechas estrictamente anclados a la nota.
6. **Cero invención y privacidad intacta**:
   - Las sugerencias de nota nunca inventan empresas, fechas, títulos ni métricas.
   - Ningún log (`INFO` o `DEBUG`) contiene `draft_note`, `note`, sugerencias de nota ni enunciados del usuario.
   - El consentimiento remoto (`resume_consent` / `consent`) se exige antes de invocar al LLM en `suggest-note`; sin proveedor/consentimiento, el usuario puede recibir plantillas deterministas locales o un mensaje claro sin llamada remota.

---

## Matriz de verificación automatizada

| Criterio | Pipeline CI | Job / Target | automated | manual_only |
| --- | --- | --- | --- | --- |
| 1. Caso `transparency`, paridad `_ACTION_GROUPS`, typos y reintentos | `backend` | `backend/tests/api/test_rewrite_fact_suggestions.py` | sí | no |
| 2. Endpoint `suggest-note` (IA, validación anti-invención y fallback determinista) | `backend` | `backend/tests/api/test_rewrite_fact_suggestions.py` | sí | no |
| 3. Bloqueo de placeholders y selección de nota en UI (`UserFactForm`) | `frontend` | `frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx` | sí | no |
| 4. Mensajes por `verification_reason` y recuperación tras `422` en UI | `frontend` | `frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx` | sí | no |
| 5. Coherencia de `selected_experience` (sin falsos `entity` en fragmentos aprobados) | `backend` | `backend/tests/api/test_rewrite_fact_suggestions.py` | sí | no |
| 6. Privacidad de logs (`INFO`/`DEBUG`) y consentimiento remoto | `backend` | `backend/tests/api/test_logging_rewrite_privacy_audit.py`, `backend/tests/api/test_rewrite_facts_privacy.py` | sí | no |
| 7. Integridad de contratos, documentación e índice de contexto | `docs` | `make check-context` / Docs & Context Index | sí | no |
| 8. Arranque y flujo HTTP en contenedor Docker | `docker-smoke` | Docker Smoke workflow | sí | no |
| 9. Calidad percibida de notas sugeridas con proveedor real (EN/ES) | — | Revisión manual en stack local | no | sí |

---

## Evidencia de verificación

- **Ref**: `09ca2c8` (GitHub Actions `run_id: 52579562750`, [CI run](https://github.com/mariomurillo/job-scan-ai/actions/runs/52579562750))
- **Modo**: `remote` (`scripts/verify_ci.py --from-spec`), fecha `2026-12-29`
- **Resumen**:
  - `Docs & Context Index`: PASS
  - `Backend`: PASS (ruff, mypy, pytest + coverage, implications)
  - `Frontend`: PASS (lint, typecheck, vitest + coverage, build)
  - `Docker Smoke`: PASS
  - `E2E (1/2)`: PASS (`E2E (2/2)` presentó un flake de timing en `rewrite-recommendations.spec.ts:86`, corregido en el commit de archivado)
- **Validación manual**: confirmada por el usuario en stack local (`scripts/verify-stack.sh --rebuild` PASS, `:8000`/`:5173`).
