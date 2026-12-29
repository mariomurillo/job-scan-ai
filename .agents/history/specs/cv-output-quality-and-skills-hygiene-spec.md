---
status: archived
archived_at: 2026-12-29
created: 2026-12-29
scope: fullstack
ci_pipelines:
  - backend
  - frontend
  - docs
  - docker-smoke
ci_test_targets:
  - backend/tests/rewrite/test_structure.py
  - backend/tests/rewrite/test_fact_rules_18.py
  - backend/tests/llm/test_llm_prompt.py
  - backend/tests/rewrite/test_llm_polish_and_rebuild.py
  - backend/tests/api/test_rewrite_fact_suggestions.py
  - backend/tests/api/test_rewrite_report_items_api.py
  - frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx
requires_docker_smoke: true
---

# Spec: Calidad editorial del CV generado, higiene de Technical Skills y auditoría de evidencia

## Problema y diagnóstico (evidencia en CV generado vs. CV pulido)

Al comparar un CV real generado por ResuMatch (`Resume Mario Murillo.pdf`, 3 páginas) contra la versión pulida manualmente para la oferta de Senior Software Engineer en Sezzle (`resume-tailored-sezzle.pdf`, 2 páginas), aparecen **tres familias de defectos** que dan señal de optimización ATS artificial y obligan a edición manual extensiva:

### 1. Fragmentación y ruido en `Technical Skills`
- **Síntoma**: tokens rotos o partidos (`Object-`, `Oriented`, `Programming / OOP`, `Exception, Handling`, `Asynchronous, Processing`, `designing and`, `building systems`, `web and`, `mobile`, `platform`, `Claude, Code`, `SQL Query` separado de `Optimization`, `Technical` separado de `Leadership`) y frases/ruido no técnico (`Architect features and services`, `Teaching`, `credit`, `express`, `Branding`, `Sourcing`, `RDMS`, `strongly-typed programming language`, `setting code standards`, `ecosystems`, `operability`).
- **Causas raíz en el código**:
  1. `backend/app/rewrite/structure.py` (`_raw_pieces`, `_should_join_skill`, `_skills`):
     - `_raw_pieces` divide por coma incluso **dentro de paréntesis**, rompiendo grupos como `AI Agents & Engineering Harnesses (Skills, Claude Code, Codex, MCPs, Plugins)`.
     - `_should_join_skill` no reúne saltos de línea con guion (`Object-\nOriented`), conectores colgantes (`designing and\nbuilding systems`, `web and\nmobile`), ni continuaciones cuando la línea previa no termina en separador (`Exception\nHandling`, `SQL Query\nOptimization`).
     - Luego Call C (`SKILL_GROUPS_INSTRUCTIONS` en `backend/app/rewrite/llm_prompt.py`) preserva cada fragmento *verbatim* y los reparte en categorías distintas.
  2. `backend/app/rewrite/confirmable.py` (`safe_display`, `_text_ok`, `_claim_free`):
     - Permite confirmar como `target="skills"` cualquier frase extraída por IA de hasta 5 palabras y 40 caracteres, sin filtrar cláusulas verbales/gerundios (`Architect features and services`, `designing and building systems`, `automating infrastructure`, `Teaching`), términos genéricos (`platform`, `credit`, `express`, `Branding`, `Sourcing`), ni typos literales del JD (`RDMS` en lugar de `RDBMS`).

### 2. Viñetas robóticas, repetitivas y tipo formulario en `Professional Experience`
- **Síntoma**:
  - Appgate acumuló **7 viñetas agregadas** al final, con formulaciones robóticas (`"Demonstrated Analytical Skills by working with the team on tasks."`, `"Used Problem Solving to identify a problem by reviewing available information."`, `"Demonstrated integrity by sharing clear updates on tasks with the team."`, `"Shared clear updates on tasks with the team for Prioritization."`), un fragmento sin verbo (`"Commitment to the platform and the features implemented."`), tiempos verbales mezclados (`Share...`/`Document...` vs `Shared...`/`Demonstrated...`) y 3 viñetas casi idénticas sobre compartir avances de tareas.
  - TravelX añadió `"Demonstrated Curiosity by asking questions to understand the topic and using the answers to inform the project."` (que el usuario tuvo que fusionar de forma natural en la viñeta de code reviews).
  - Merlin añadió `"Provided technical guidance to other team members as a tech lead."`, redundante con la viñeta existente justo encima (`"Served as Tech Lead guiding and mentoring junior and mid-level engineers..."`).
  - Este exceso empujó el CV de 2 páginas limpias a 3 páginas.
- **Causas raíz en el código**:
  1. `backend/app/rewrite/user_facts.py` (`_check_statement`, error `fact_without_keyword`) exige el nombre literal del skill en la viñeta, y `backend/app/services/rewrite_fact_suggestions.py` (`_INSTRUCTIONS` + `framing = {"demonstrated", "showcased", ...}`) empuja al LLM a generar fórmulas `"Demonstrated <Skill> by..."` o `"Used <Skill> to..."`.
  2. No existe detección de **solapamiento léxico / cuasi-duplicados** contra otras viñetas (existentes o agregadas) de la misma experiencia, ni alerta cuando una experiencia acumula demasiadas viñetas de `user_fact`.
  3. `normalize_user_bullet` (`backend/app/rewrite/hygiene.py`) no bloquea fragmentos sin verbo ni alinea el tiempo verbal frente a `is_current_entry`.

### 3. Herramientas solo en `Technical Skills` sin respaldo en `Professional Experience`
- **Síntoma**: `GitLab`, `Elasticsearch`, `SQS`, `transactional outboxes`, `NewRelic`, `Prometheus` y `React Native` aparecen en `Technical Skills` pero en **ninguna** viñeta ni `Tech Stack` de las experiencias. En entrevistas exigentes esto genera fricción y obligó a podarlas manualmente.
- **Causa raíz en el código**:
  - `UserFact(target="skills")` (Decisión 18) inserta el skill únicamente en `Technical Skills` (y no lo imprime en experiencia), pero ni `report_items.py` ni la UI de revisión auditan qué skills del borrador carecen de respaldo en experiencia antes de exportar.

---

## Invariantes que se preservan

- **Determinismo, fail-closed y cero invención**: ninguna herramienta ni afirmación se inventa en las viñetas de experiencia; toda auditoría y limpieza estructural es determinista.
- **Decisiones 16, 17, 18 y 19 intactas**: no se cambia DDL, no se altera `ENGINE_VERSION` ni los goldens congelados de escaneo, ni se rompe el contrato de `UserFact` / `entry_ids` ni la privacidad de logs/LLM.
- **Control del usuario**: los skills sin respaldo en experiencia nunca se eliminan en silencio; se señalan claramente para que el usuario decida conservarlos o descartarlos en 1 clic.

---

## Solución propuesta

### Pilar A — Integridad de parseo y unión de `Technical Skills` (`structure.py`)
1. **Separación consciente de paréntesis en `_raw_pieces`**: no dividir por `,` ni `;` dentro de paréntesis `(...)`, manteniendo intactos grupos como `Java (Core Java, Advanced Java, ORM)` o `AI Agents & Engineering Harnesses (Skills, Claude Code, Codex, MCPs, Plugins)`.
2. **Unión de saltos de línea en `_should_join_skill`**:
   - **Guion de corte de línea**: si `tail_frag` termina en `-` y `head_frag` empieza con letra, unir sin espacio (o conservando guion compuesto según corresponda, p. ej. `Object-` + `Oriented` → `Object-Oriented`, nunca dejando `Object-` como ítem independiente).
   - **Conectores colgantes**: unir si `tail_frag` termina en conector (`and`, `&`, `/`, `of`, `for`, `in`, `with`) o si `head_frag` empieza con conector (`and `, `or `), evitando `designing and` / `building systems` o `web and` / `mobile`.
   - **Paréntesis abiertos multilínea**: mantener la unión mientras `open_parens > close_parens` incluso si el grupo abarca más de 2 líneas.
   - **Continuación sin separador final**: si la línea anterior no terminó en `,`/`;`/`|` y el fragmento siguiente continúa una frase técnica conocida o empieza en minúscula (`Exception` + `Handling`, `Asynchronous` + `Processing`, `Relational Schema` + `Design`, `SQL Query` + `Optimization`), unir antes de emitir `skill_item`.
3. **Guardia de fragmentos malformados antes de Call C**: evitar que tokens claramente rotos (terminados en `-` o en conector colgante, o con paréntesis desbalanceados) entren a `SKILL_GROUPS_INSTRUCTIONS` como skills independientes.

### Pilar B — Filtro de calidad para skills confirmables y extracción IA del JD (`confirmable.py`, `llm/prompt.py`)
1. **Prompt de extracción de skills del JD (`backend/app/llm/prompt.py`)**:
   - Cuando la IA configurada en Settings está activa en el escaneo, reforzar el prompt de extracción para pedir únicamente tecnologías, herramientas, lenguajes, plataformas y prácticas técnicas concretas (sintagmas nominales breves).
   - Instruir explícitamente omitir cláusulas verbales de responsabilidades (`Architect features and services`, `designing and building systems`, `setting code standards`), ruido genérico (`Teaching`, `Branding`, `Sourcing`, `credit`, `express`) y corregir/evitar typos obvios del JD (`RDMS` → `RDBMS`).
2. **Endurecer `safe_display` (R1) para skills no presentes en taxonomía (`confirmable.py`)**:
   - Rechazar frases lideradas por verbos/gerundios de responsabilidad del JD (`architect`, `designing`, `building`, `optimize`, `automating`, `setting`, `deliver`, `develop`, `maintain`, `coordinate`, `mentor`, `teaching`, `sourcing`, `branding`) como `target="skills"`.
   - Mantener una lista cerrada de ruido genérico no técnico (`platform`, `ecosystems`, `credit`, `express`, `operability`, `technology choices`, `web applications` cuando no corresponden a tecnología concreta) excluida de `target="skills"`.
   - Limitar frases no-taxonomía confirmables en `target="skills"` a sintagmas nominales concisos (`<= 3` palabras; frases más largas siguen pudiendo trabajarse como contexto de `bullet`, no como etiqueta en Technical Skills).
3. **Normalización de typos conocidos del JD**: mapear variantes erróneas conocidas (p. ej. `RDMS` → `RDBMS`) hacia su forma canónica de taxonomía en lugar de imprimir el typo del JD en `Technical Skills`.

### Pilar C — Redacción natural de soft skills, pulido IA del borrador y anti-relleno (`rewrite_fact_suggestions.py`, `rewrite/llm_prompt.py`, `user_facts.py`, `hygiene.py`, `UserFactForm.tsx`)
1. **Prohibir fórmulas robóticas en sugerencias IA (`rewrite_fact_suggestions.py`)**:
   - Actualizar `_INSTRUCTIONS` en `rewrite_fact_suggestions.py` para prohibir explícitamente inicios tipo autoevaluación (`"Demonstrated <Skill>..."`, `"Showcased <Skill>..."`, `"Used <Skill> to..."`, o apéndices forzados como `"for Prioritization"` / `"for Integrity"`).
   - Instruir voz ejecutiva natural orientada a acción concreta y resultado/contexto real de la nota del usuario.
   - Permitir en `_check_statement` (`fact_without_keyword`) formas morfológicas/adverbiales naturales del soft skill (p. ej. `transparent`/`transparently` para `transparency`, `prioritized`/`prioritizing` para `prioritization`, `analyzed`/`analytical` para `analytical skills`, `mentored` para `mentorship`) para no forzar sustantivos capitalizados artificiales en medio de una oración.
2. **Pulido IA de viñetas del borrador (`Call A — BULLET_POLISH_INSTRUCTIONS` en `backend/app/rewrite/llm_prompt.py`)**:
   - Cuando la IA configurada en Settings está habilitada para el rewrite (`use_llm=True`, con `consent` + `resume_consent` vigentes), reforzar `BULLET_POLISH_INSTRUCTIONS` para que reescriba viñetas rígidas o de estilo autoevaluación (incluidos `user_fact` con prioridad 0 en `select_bullets_for_polish`, como `"Demonstrated ..."`, `"Used <Skill> to..."` o `"Commitment to..."`) a voz ejecutiva senior, natural y alineada en tiempo verbal con el resto de la experiencia.
   - Toda salida de `Call A` sigue pasando íntegramente por `verify_item` / `enforce_draft` (*fail-closed*, cero invención de hechos, métricas, empresas ni fechas; fallback determinista si se rechaza o la IA está apagada).
3. **Validación de oración completa y coherencia de tiempo verbal**:
   - Rechazar en `_check_statement` fragmentos sin verbo de acción (p. ej. `"Commitment to the platform and the features implemented."`).
   - En `normalize_user_bullet`, alinear el verbo inicial con el tiempo de la experiencia (`is_current_entry`: pasado para roles previos, consistente en el rol actual) evitando mezclar imperativos (`Share...`, `Document...`) con pasado (`Shared...`).
4. **Detección de redundancia y límite suave por experiencia**:
   - Antes de aceptar una nueva viñeta de `user_fact`, calcular solapamiento léxico (stems sin stopwords) contra las viñetas existentes y otros `user_fact` del mismo `entry_id`. Si supera umbral alto (p. ej. Jaccard `>= 0.50` o cobertura `>= 0.65` de stems), rechazar/avisar (`fact_redundant_bullet`) para evitar duplicar `"clear updates on tasks with the team"` o `"Provided technical guidance..."` junto a una viñeta de Tech Lead existente.
   - Mostrar aviso suave en `UserFactForm` cuando la experiencia ya tiene `>= 2` viñetas agregadas por usuario (advirtiendo sobre longitud/páginas y sugiriendo consolidar).

### Pilar D — Auditoría de herramientas "solo en Skills" (`report_items.py` y Review UI)
1. **Cálculo determinista en backend**:
   - Cruzar los ítems activos (`decision != "rejected"`) de `role="skill"` en `Technical Skills` contra los skills/términos mencionados en `Professional Experience` (`bullet` + `entry_tech_stack`) y `Projects`/`Summary`.
   - Exponer en `RewriteOut` (o en un `ReportItem` estructurado `id="skills_without_experience_evidence"`, `status="needs_input"`) la lista exacta de ítems presentes **solo en Skills** (p. ej. `GitLab`, `Elasticsearch`, `SQS`, `NewRelic`, `Prometheus`, `React Native`).
2. **Panel de revisión accionable en frontend**:
   - Mostrar un aviso claro y no bloqueante en la revisión del borrador: *"These skills appear only in Technical Skills and are not mentioned in your Experience bullets. Keep only the ones you can defend in depth in an interview."*
   - Permitir marcar cada ítem sin respaldo como `rejected` en 1 clic desde ese aviso (reutilizando `PATCH /api/v1/rewrites/{rid}`), sin tocar hechos persistidos ni romper la trazabilidad.

---

## Criterios de aceptación (comportamiento observable)

1. **Sin fragmentación de skills en saltos de línea ni paréntesis**: al parsear y categorizar un CV con `Object-\nOriented\nProgramming / OOP`, `Exception\nHandling`, `SQL Query\nOptimization` y `AI Agents (Skills, Claude Code, Codex, MCPs)`, ningún término queda partido en fragmentos sueltos ni separado entre categorías.
2. **Sin ruido ni frases del JD en `Technical Skills`**: frases verbales/gerundios (`Architect features and services`, `designing and building systems`, `Teaching`, `Branding`, `Sourcing`) y typos conocidos (`RDMS`) no se ofrecen ni insertan en bruto en `Technical Skills`.
3. **Viñetas de soft skills naturales**: las sugerencias IA generadas no comienzan con `"Demonstrated <Skill> by..."` ni `"Used <Skill> to..."`, rechazan fragmentos sin verbo (`"Commitment to..."`) y aceptan formas naturales del skill (`transparent`, `prioritized`, etc.).
4. **Sin viñetas duplicadas ni redundantes por experiencia**: intentar agregar una viñeta con alto solapamiento frente a otra existente o agregada en el mismo `entry_id` dispara aviso/rechazo `fact_redundant_bullet`; al tener `>= 2` viñetas agregadas en una experiencia la UI muestra aviso de concisión/páginas.
5. **Auditoría visible de skills sin respaldo en experiencia**: el borrador identifica de forma determinista los skills presentes únicamente en `Technical Skills` (sin mención en experiencia) y la UI permite descartarlos en 1 clic antes de exportar.
6. **Privacidad e invariantes intactos**: cero fugas de notas/enunciados en logs (`INFO`/`DEBUG`), `ENGINE_VERSION` y goldens sin cambios, sin DDL nuevo.

---

## Matriz de verificación automatizada

| Criterio | Pipeline CI | Job / Target | automated | manual_only |
| --- | --- | --- | --- | --- |
| 1. Parseo de skills multilínea y paréntesis sin fragmentación | `backend` | `backend/tests/rewrite/test_structure.py` | sí | no |
| 2. Prompt de extracción JD y filtro R1 contra ruido/frases y typos (`RDMS`) | `backend` | `backend/tests/llm/test_llm_prompt.py`, `backend/tests/rewrite/test_fact_rules_18.py` | sí | no |
| 3. Redacción natural de soft skills, pulido `Call A` *fail-closed* y anti-duplicados | `backend` | `backend/tests/api/test_rewrite_fact_suggestions.py`, `backend/tests/rewrite/test_llm_polish_and_rebuild.py` | sí | no |
| 4. Auditoría determinista de skills sin respaldo en experiencia | `backend` | `backend/tests/api/test_rewrite_report_items_api.py` | sí | no |
| 5. UI de aviso de redundancia/límite suave y poda 1-clic de skills-only | `frontend` | `frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx` y tests de review | sí | no |
| 6. Integridad de contratos, documentación e índice de contexto | `docs` | `make check-context` / Docs & Context Index | sí | no |
| 7. Arranque y flujo HTTP en contenedor Docker | `docker-smoke` | Docker Smoke workflow | sí | no |
| 8. Revisión editorial en CV real exportado (PDF/DOCX, 2 páginas) | — | Revisión manual en stack local | no | sí |

---

## Evidencia de verificación

- **Ref**: `249d3cc` (GitHub Actions `run_id: 52601941079`, [CI run](https://github.com/mariomurillo/job-scan-ai/actions/runs/52601941079), PR #9)
- **Modo**: `remote` (GitHub Actions `pull_request`), fecha `2026-12-29`
- **Resumen**: 8/8 PASS (`Detect Changes`, `Docs & Context Index`, `Backend`, `Frontend`, `Docker Smoke`, `E2E (1/2)`, `E2E (2/2)`, `CI Gate`).
- **Validación manual**: confirmada por el usuario en stack local (`scripts/verify-stack.sh --rebuild` PASS, `:8000`/`:5173`).
