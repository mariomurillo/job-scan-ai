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
  - backend/tests/rewrite/test_builder_dedupe_and_hygiene.py
  - backend/tests/rewrite/test_skills_hygiene_and_audit.py
  - backend/tests/api/test_rewrite_fact_suggestions.py
  - backend/tests/rewrite/test_export_pdf_ats.py
  - frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx
requires_docker_smoke: true
---

# Spec: Pulido editorial de CV, deduplicación de viñetas, categoría AI y legibilidad ATS del PDF

## Problema y diagnóstico (evidencia en `resume-tailored-3a636972.pdf`)

Tras aplicar las mejoras de `cv-output-quality-and-skills-hygiene-spec.md`, una prueba real con el JD de Senior Software Engineer en Sezzle produjo `resume-tailored-3a636972.pdf` (2 páginas, notablemente más limpio), pero todavía persisten **5 defectos concretos** que afectan el estándar Senior/Lead y la lectura ATS:

1. **Viñeta duplicada palabra por palabra en Appgate (crítico)**:
   - `"Optimize critical PostgreSQL queries and data access patterns, cutting execution time from 27 minutes to under 1 second..."` aparece dos veces seguidas.
   - **Causa raíz**: `backend/app/rewrite/builder.py` tiene `_dedupe_skills()` para `Technical Skills`, pero **no** deduplica viñetas idénticas o casi idénticas dentro de la misma entrada laboral (`ExperienceEntry`) cuando el CV de entrada (o una normalización de `hygiene.py`) deja dos bullets iguales.
2. **Sugerencias de soft skills demasiado básicas para perfil Senior/Lead**:
   - `"Shared clear task updates with the team, communicating progress."` y `"Prioritized tasks by urgency and impact, then shared the plan with the team."` (generadas desde la herramienta de sugerencia de notas + IA) son limpias pero suenan junior frente al resto del rol en Appgate.
   - **Causa raíz**: `backend/app/services/rewrite_fact_note_coaching.py` genera plantillas genéricas sin leer el nivel de seniority del rol (`Senior` / `Lead` / `Staff` / `Principal`), y `UserFactForm.tsx` no orienta al usuario para incluir alcance técnico/de stakeholders en perfiles senior.
3. **`Large Language Models` mal ubicado en `Databases & Messaging`**:
   - Aparece dentro de `Databases & Messaging` en lugar de `AI-Enabled Engineering`.
   - **Causa raíz**: en la taxonomía `large language models` tiene `group == "data"`; `find_skill_insert_slot` (`backend/app/rewrite/hygiene.py`) mapea `"data"` a `"database"`/`"data"` sin una ruta prioritaria para conceptos de IA/LLM hacia grupos etiquetados como `AI` / `ML` / `LLM`.
4. **Typos y micro-inconsistencias de formato**:
   - `highvolume` (en Almundo) no está en `TECH_TYPO_TABLE` (`hygiene.py`).
   - Espaciado inconsistente alrededor de guiones de fechas (`Aug 2020-Apr 2022` vs. `Jul 2022 - Apr 2023`) porque `_PDF_CHAR_MAP` en `backend/app/rewrite/export/pdf.py` traduce `\u2014` → `" - "` pero `\u2013` → `"-"` sin normalizar espacios alrededor de rangos de fechas.
   - Encabezados de empresa con separador inconsistente (p. ej. Heinsohn sin separador consistente cuando el título/empresa se parsea con paréntesis `(Client: ...)`).
   - Mezcla innecesaria de tiempos verbales dentro del rol actual (`Architect and develop` / `Optimize` junto a `Led` / `Built`).
5. **Calidad de extracción ATS / PDF (`export/pdf.py`)**:
   - `pdf.py` usa `Helvetica` (fuente Type-1 sin CMap Unicode embebido; visualmente `I` y `l` se confunden en OCR/extractores produciendo `Al-enabled` o `Cl/CD`) y dibuja viñetas con `spec.bullet_prefix + escape(t)` sin sangría francesa (`bulletText` / `bulletIndent`), desalineando líneas envueltas en página 2.
   - No existe una prueba automatizada de extracción round-trip de texto sobre el PDF exportado (`to_pdf(...)` → extractor PDF) que verifique orden lineal de lectura (`Certifications, Training & Awards`), preservación exacta de `AI` / `CI/CD` y ausencia de duplicados.

---

## Invariantes que se preservan

- **Determinismo, fail-closed y cero invención**: toda deduplicación, normalización de fechas/typos y enrutamiento de categoría AI es 100% determinista; las sugerencias de notas senior siguen usando placeholders `[...]` sin inventar hechos.
- **Privacidad y contratos**: sin fugas de notas/enunciados en logs (`INFO`/`DEBUG`), sin cambios de DDL, sin alterar `ENGINE_VERSION` ni goldens de escaneo.
- **Compatibilidad de exportación**: `to_pdf` mantiene compatibilidad cuando `reportlab` no está instalado (`501`) y fallback limpio si no hay fuente TrueType local disponible.

---

## Solución propuesta

### Pilar 1 — Deduplicación determinista de viñetas por experiencia (`builder.py`)
1. Añadir `_dedupe_experience_bullets()` en `backend/app/rewrite/builder.py` (ejecutado tras `apply_hygiene` para capturar tanto duplicados del CV original como duplicados revelados tras normalización de typos/verbos):
   - Dentro de cada `entry_id`, normalizar cada viñeta activa (`role == "bullet"`, `decision != "rejected"`) por texto casefolded sin puntuación final (`squash(re.sub(r"[^\w\s]", "", text.casefold()))`) y por `vocab_stems`.
   - Si dos viñetas en la misma experiencia son idénticas (exactas tras normalización) o casi idénticas (Jaccard de stems `>= 0.90`), marcar la segunda como `op="drop"`, `decision="accepted"` con razón explícita (`"Removed duplicate bullet in the same experience."`) y registrar el `Change` revisable correspondiente para mantener 100% de trazabilidad.

### Pilar 2 — Coaching de notas y sugerencias calibradas por seniority (`rewrite_fact_note_coaching.py`, `rewrite_fact_suggestions.py`, `UserFactForm.tsx`)
1. **Detección determinista de seniority del rol**:
   - A partir del título de la experiencia seleccionada (`entry.title`) o del titular del CV (`model.headline`), clasificar `seniority_tier: Literal["senior_lead", "standard"]` (activado cuando contiene `senior`, `lead`, `staff`, `principal`, `architect`, `manager`, `director`). No se envían nombres de empresa ni PII.
2. **Plantillas y prompt de notas nivel Senior/Lead (`rewrite_fact_note_coaching.py`)**:
   - Pasar `seniority_tier` al prompt de `suggest_note` y a `deterministic_note_suggestions`:
     - Para `senior_lead`, evitar plantillas básicas de reporte de tareas (`"Shared clear task updates..."`) y proponer plantillas con alcance de arquitectura, trade-offs, riesgos de entrega o alineación entre ingeniería y producto (con placeholders `[...]`, p. ej.: `"Aligned engineering and product stakeholders on [architecture/delivery trade-offs] and risks for [system/initiative]"` o `"Prioritized [reliability/technical debt/feature] trade-offs with [stakeholders] based on [business/system impact]"`).
3. **Orientación en `UserFactForm.tsx`**:
   - Mostrar un aviso breve de calibración en el panel de sugerencias de soft skills recordando incluir alcance técnico o de negocio (sistema, trade-off o stakeholders) para evitar viñetas genéricas en roles Senior/Lead.

### Pilar 3 — Enrutamiento de skills de IA/LLM a la categoría `AI` (`hygiene.py`, `llm_prompt.py`)
1. **Regla explícita en `find_skill_insert_slot` (`backend/app/rewrite/hygiene.py`)**:
   - Añadir `_AI_SKILL_RE` / conjunto cerrado para conceptos de IA/LLM (`large language model`, `llm`, `llms`, `claude`, `claude code`, `codex`, `mcp`, `mcps`, `ai agent`, `generative ai`, `rag`, `prompt engineering`, `openai`, `anthropic`, `machine learning`, `deep learning`).
   - Cuando un skill coincida con IA/LLM, priorizar grupos cuya etiqueta contenga `ai`, `machine learning`, `ml` o `llm` (p. ej. `AI-Enabled Engineering`) **antes** de `Databases & Messaging` o `Technical Skills`.
2. **Refuerzo en `Call C` (`SKILL_GROUPS_INSTRUCTIONS` en `backend/app/rewrite/llm_prompt.py`)**:
   - Indicar explícitamente que conceptos y herramientas de IA/LLM (`Large Language Models`, `Claude Code`, `Codex`, `MCPs`) deben agruparse en la categoría de IA y nunca en `Databases & Messaging`.

### Pilar 4 — Typos compuestos, consistencia de encabezados, fechas y tiempos verbales (`hygiene.py`, `export/layout.py`, `export/pdf.py`, `llm_prompt.py`)
1. **Typos compuestos en `TECH_TYPO_TABLE` (`hygiene.py`)**:
   - Añadir reglas cerradas: `\bhighvolume\b` → `high-volume`, `\bfulltime\b` → `full-time`, `\bendtoend\b` → `end-to-end`, `\bmissioncritical\b` → `mission-critical`.
2. **Normalización uniforme de guiones en rangos de fechas (`export/layout.py` y `export/pdf.py`)**:
   - Normalizar separadores de rangos de fechas (`May 2023 – Present`, `Aug 2020 - Apr 2022`) con espaciado uniforme (`" - "` en PDF y `" – "` en DOCX) para eliminar variaciones tipo `2020-Apr` vs. `2022 - Apr`.
3. **Consistencia de separador en encabezados de experiencia (`export/layout.py`, `export/pdf.py`)**:
   - Garantizar que toda entrada laboral con cargo y empresa (incluidas las que contienen `(Client: ...)`, como Heinsohn) renderice con el mismo separador (`Title - Company | Dates` en PDF y `Title — Company | Dates` en DOCX).
4. **Coherencia de tiempo verbal en rol actual (`llm_prompt.py` / `hygiene.py`)**:
   - Reforzar `BULLET_POLISH_INSTRUCTIONS` para mantener tiempo verbal consistente dentro de cada experiencia (en roles previos siempre pasado; en el rol actual, usar pasado para logros puntuales ya completados o presente consistente para responsabilidades continuas, evitando alternancias arbitrarias).

### Pilar 5 — Maquetación y legibilidad ATS del PDF (`export/pdf.py`)
1. **Sangría francesa real en viñetas**:
   - Reemplazar `spec.bullet_prefix + escape(t)` por `Paragraph(escape(t), styles["bullet"], bulletText=...)` con `bulletIndent` y `leftIndent` bien definidos, garantizando alineación limpia en saltos de página (página 1 y página 2) y copiado limpio a texto plano.
2. **Fuente TrueType Unicode embebida con fallback**:
   - Registrar una fuente sans-serif TrueType con CMap Unicode completo cuando esté disponible en el entorno/paquete (p. ej. `DejaVuSans` / `LiberationSans` en Linux/Docker, con fallback seguro a `Helvetica`), eliminando ambigüedades `AI`/`Al` y `CI/CD`/`Cl/CD` y mejorando la extracción de acentos (`Quindío`, `Río`, `Protección`).
3. **Orden lineal verificable en `Certifications, Training & Awards`**:
   - Asegurar flujo estrictamente lineal de arriba hacia abajo sin reordenamiento de fechas respecto a los títulos, y validar con prueba automatizada de extracción de texto PDF (`pypdf` / `pdfplumber`) sobre la salida de `to_pdf(...)`.

---

## Criterios de aceptación (comportamiento observable)

1. **Cero viñetas duplicadas por experiencia**: si una experiencia contiene dos viñetas idénticas o con Jaccard de stems `>= 0.90` (incluyendo tras normalización de higiene), el borrador marca la duplicada como `drop` y el CV exportado la incluye una sola vez.
2. **Sugerencias de nota calibradas para Senior/Lead**: al solicitar `suggest-note` para una experiencia con título `Senior` / `Lead` / `Staff` / `Principal`, las notas sugeridas reflejan alcance técnico/de stakeholders (no tareas genéricas de actualización de estatus).
3. **`Large Language Models` en categoría AI**: al insertar o categorizar `Large Language Models` en un CV que tiene un grupo `AI-Enabled Engineering` (o etiqueta con `AI`), se ubica en ese grupo y nunca en `Databases & Messaging`.
4. **Typos, fechas y encabezados consistentes**: `highvolume` se corrige a `high-volume`; todos los rangos de fechas usan espaciado uniforme alrededor del guion; los encabezados con `(Client: ...)` (como Heinsohn) conservan el mismo separador cargo–empresa que el resto.
5. **PDF ATS-friendly verificable**: el PDF generado con `to_pdf(...)` usa sangría francesa (`bulletText`), extrae literalmente `"AI-enabled"`, `"CI/CD"`, los títulos de `Certifications, Training & Awards` en orden lineal antes/junto a sus fechas, y preserva texto limpio al extraerlo.
6. **Invariantes intactos**: cero fugas de notas/enunciados en logs (`INFO`/`DEBUG`), `ENGINE_VERSION` y goldens sin cambios, sin DDL nuevo.

---

## Matriz de verificación automatizada

| Criterio | Pipeline CI | Job / Target | automated | manual_only |
| --- | --- | --- | --- | --- |
| 1. Deduplicación de viñetas y typos compuestos (`highvolume`) | `backend` | `backend/tests/rewrite/test_builder_dedupe_and_hygiene.py` | sí | no |
| 2. Coaching de notas calibrado por seniority (`senior_lead`) | `backend` | `backend/tests/api/test_rewrite_fact_suggestions.py` | sí | no |
| 3. Enrutamiento de `Large Language Models` a categoría AI | `backend` | `backend/tests/rewrite/test_skills_hygiene_and_audit.py` | sí | no |
| 4. Normalización de fechas, encabezados y extracción round-trip del PDF | `backend` | `backend/tests/rewrite/test_export_pdf_ats.py` | sí | no |
| 5. Aviso de calibración senior en `UserFactForm` | `frontend` | `frontend/src/features/rewrite/__tests__/UserFactForm.test.tsx` | sí | no |
| 6. Integridad de contratos, documentación e índice de contexto | `docs` | `make check-context` / Docs & Context Index | sí | no |
| 7. Arranque y flujo HTTP en contenedor Docker | `docker-smoke` | Docker Smoke workflow | sí | no |
| 8. Copia-pega manual del PDF generado en bloc de notas y revisión visual | — | Revisión manual en stack local | no | sí |

---

## Evidencia de verificación

- **Ref**: `249d3cc` (GitHub Actions `run_id: 52601941079`, [CI run](https://github.com/mariomurillo/job-scan-ai/actions/runs/52601941079), PR #9)
- **Modo**: `remote` (GitHub Actions `pull_request`), fecha `2026-12-29`
- **Resumen**: 8/8 PASS (`Detect Changes`, `Docs & Context Index`, `Backend`, `Frontend`, `Docker Smoke`, `E2E (1/2)`, `E2E (2/2)`, `CI Gate`). Nota: en PDF se mantuvo `Helvetica` estándar ATS para preservar compatibilidad con `formatting.fonts` y la calibración de páginas, junto con sangría francesa `bulletText` y extracción verificada con `pdfplumber`.
- **Validación manual**: confirmada por el usuario en stack local (`scripts/verify-stack.sh --rebuild` PASS, `:8000`/`:5173`).
