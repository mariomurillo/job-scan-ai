# jobscan-clone: índice de especificación

Clon local de la funcionalidad principal de Jobscan (escaneo de CV contra una descripción de puesto, con "match rate" y verificaciones ATS). Este directorio contiene SOLO la especificación. Cada plan en `plans/` está pensado para que un agente lo implemente de forma independiente.

## Cómo leer esto

1. `specs/00-overview.md`: alcance de producto, flujos, MVP y no-objetivos.
2. `specs/01-contracts.md`: **fuente única de verdad** de los esquemas de datos y de las firmas entre bibliotecas. Si un plan y este archivo se contradicen, gana `01-contracts.md`. Los contratos HTTP están en `plans/02-backend-api-data-model.md` (y los del historial en `plans/09-history-tracking.md`).
3. `plans/NN-*.md`: un plan por unidad de trabajo.

## Arquitectura

```
┌────────────────────────── browser ──────────────────────────┐
│ React + Vite + TS (frontend/)                               │
│  ScanPage ─► ReportPage ─► HistoryPage                      │
└───────────────┬─────────────────────────────────────────────┘
                │ HTTP JSON / multipart, prefix /api/v1
┌───────────────▼─────────────────────────────────────────────┐
│ FastAPI (backend/app)                                       │
│  api/        routers (scans, resumes, health, taxonomy)     │
│  services/   scan_service: orquesta el pipeline             │
│  parsing/    PDF/DOCX/text ─► ParsedDocument      (plan 03) │
│  nlp/        tokenize, stem, taxonomy, JD analysis (plan 04)│
│  scoring/    match + match rate                    (plan 05)│
│  checks/     searchability, recruiter tips, format (plan 06)│
│  llm/        hook opcional, desactivado            (plan 11)│
│  db/         SQLAlchemy + SQLite                   (plan 02)│
└───────────────┬─────────────────────────────────────────────┘
                │
        data/jobscan.db  +  data/uploads/<sha256>.<ext>
```

Pipeline de un escaneo (síncrono, objetivo < 2 s):

```
upload/paste ─► parse_resume() ─► ParsedDocument ─┐
JD text ──────► analyze_job()  ─► JobAnalysis ────┼─► match_skills() ─► SkillMatch[]
                                                  ├─► run_checks()   ─► CheckResult[]
                                                  └─► compute_match_rate() ─► ScanReport ─► SQLite
```

Decisiones de stack (fijas):

| Tema | Decisión | Motivo |
|---|---|---|
| Frontend | React 18, Vite 5, TypeScript 5, React Router 6, TanStack Query 5, CSS Modules | Vite 5 funciona con Node 18 (la máquina tiene Node 18.20). No subir a Vite 7 |
| Backend | Python >= 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Uvicorn | default pedido |
| DB | SQLite (archivo `data/jobscan.db`), sin Alembic en MVP (`create_all`) | simplicidad local |
| PDF | `pdfplumber` (sobre `pdfminer.six`, licencia MIT) | da posiciones, fuentes y tablas; se evita PyMuPDF por AGPL |
| DOCX | `python-docx` | estándar |
| NLP | propio + `snowballstemmer` (puro Python) | sin modelos pesados, sin red, sin LLM |
| Tests | `pytest`, `httpx`; `vitest` + Testing Library; Playwright para e2e | |

## Planes y dependencias

| # | Plan | Depende de | Puede ir en paralelo con |
|---|---|---|---|
| 01 | `plans/01-scaffolding.md` | ninguno | (bloquea a todos; es corto) |
| 02 | `plans/02-backend-api-data-model.md` | 01 | 03, 04, 07 |
| 03 | `plans/03-resume-parsing.md` | 01 | 02, 04, 07 |
| 04 | `plans/04-keyword-extraction.md` | 01 | 02, 03, 07 |
| 05 | `plans/05-matching-scoring.md` | 01, contratos de 04 | 03, 06, 07, 08 |
| 06 | `plans/06-ats-checks.md` | 01, contratos de 03 y 04 | 05, 07, 08 |
| 07 | `plans/07-frontend-shell-scan.md` | 01 | 02 a 06 (usa mocks) |
| 08 | `plans/08-frontend-report.md` | 07 | 02 a 06 (usa mocks) |
| 09 | `plans/09-history-tracking.md` | 02, 07 | 05, 06, 08 |
| 10 | `plans/10-testing-e2e.md` | 02 a 09 | ninguno (integración final) |
| 11 | `plans/11-llm-hook.md` (opcional) | 04, 05 | cualquiera |
| 12 | `plans/12-local-dev-docker.md` | 01 (verificación final: 02) | 02 a 09 |
| 13a | `plans/13a-llm-providers-core.md` (opcional) | 11 | 14a, 15b |
| 13a2 | `plans/13a2-llm-adapters.md` | 13a | 13b, 14a, 15b |
| 13b | `plans/13b-llm-secrets-settings.md` | 13a | 13a2, 14a, 15b |
| 13c | `plans/13c-llm-security-privacy-api.md` | 13a, 13a2, 13b | 14a (usa mocks), 14b, 15b |
| 14a | `plans/14a-llm-settings-ui.md` | 07, 08, contratos de 13c | 13a a 13c, 14b, 15b |
| 14b | `plans/14b-llm-report-indicator-and-exclusion-fix.md` | 13a, 13a2, 13b, 08 | 13c, 14a, 15b |
| 15b | `plans/15b-llm-configure-cli-docker.md` | 13a | 13a2 a 14b |
| 15 | `plans/15-llm-providers-tests-docs.md` | 13a a 14b, 15b | ninguno (integración final) |
| 16a | `plans/16a-prereq-parser-engine-fixes.md` (verificación y cierre: columnas, orden de lectura, secciones, resumen) | 03, arreglos del parser en curso | 16a2 |
| 16a2 | `plans/16a2-prereq-title-stem-acceptance.md` (verificación y cierre: título, raíces, alias, nivel; bug de `education`; versión y golden) | 04, 05, 06, arreglos en curso | 16a |
| 16b | `plans/16b-resume-model-grounding.md` (modelo, procedencia, puerta de confianza, solo inglés) | 16a, 16a2 | 16f (usa mocks) |
| 16b3 | `plans/16b3-implications-model.md` (implicaciones curadas entre skills) | 16b | 16f |
| 16b4 | `plans/16b4-implications-seed-curation.md` (semilla de `implications.json`, curación, tests de datos) | 16b3 (mismo agente) | 16f |
| 16b2 | `plans/16b2-grounding-checker.md` (borrador, operaciones, verificador) | 16b, 16b3, 16b4 | 16f |
| 16c | `plans/16c-deterministic-rewrite-engine.md` | 16b2 | 16f |
| 16e | `plans/16e-rewrite-api-persistence.md` | 16c | 16f |
| 16e2 | `plans/16e2-rewrite-export.md` (DOCX, TXT, MD, PDF A4 con extra `pdf`) | 16b2 (endpoint: 16e) | 16c2, 16d, 16f |
| 16c2 | `plans/16c2-user-confirmed-facts.md` (formulario estructurado de datos del usuario) | 16c, 16e | 16e2, 16f |
| 16d | `plans/16d-llm-rewrite-privacy.md` (reescritura con LLM, activada por borrador) | 16c2, 13a a 13c | 16e2, 16f |
| 16f | `plans/16f-rewrite-review-ui.md` | 07, 08, 14a, contratos de 16b2, 16c2, 16e | 16b a 16e2 (usa mocks) |
| 16g | `plans/16g-rewrite-tests-docs.md` | todos los 16 | ninguno (integración final) |
| 17a | `plans/17a-location-model-checker.md` (ubicación confirmada por el usuario: modelo, validación, verificador) | 16b2, 16c2, 16e | 17b, 17c |
| 17a2 | `plans/17a2-location-api-export.md` (ubicación: columna, rutas `/location`, exportación, privacidad) | 17a (mismo agente) | 17b, 17c |
| 17b | `plans/17b-condense-words.md` (recorte determinista de viñetas para 400 a 1 000 palabras) | 16c, 16e | 17a, 17a2, 17c |
| 17c | `plans/17c-page-estimate.md` (estimador de páginas A4 validado contra el PDF) | 16e2 | 17a, 17a2, 17b |
| 17c2 | `plans/17c2-fit-pages.md` (densidad compacta + recorte para caber en 2 páginas) | 17b, 17c | 17a2 |
| 17d | `plans/17d-report-recommendations.md` + `plans/17d2-report-items-table.md` (`report_items`: qué se hace con cada aviso del reporte) | 17a2, 17b, 17c2 | 17e (usa mocks) |
| 17e | `plans/17e-review-ui.md` (panel, formulario de ubicación, palabras y páginas) | 16f, contratos de 17a2 a 17d | 17a a 17d (usa mocks) |
| 17f | `plans/17f-tests-docs.md` (adversarios, ida y vuelta, e2e, docs) | todos los 17 | ninguno (integración final) |
| 18a | `plans/18a-fact-schema-legacy-fingerprint.md` (`UserFact` con `entry_ids`, carga de datos 16c2, huella de entrada, helpers de test) | 16c2, 16e, 17a2 | ninguno (bloquea al resto del 18) |
| 18b | `plans/18b-confirmable-skills-filter.md` + `plans/18b2-fact-validation-rules.md` (`allowed_targets`/`is_confirmable` con filtro R1; reglas de validación, solapes) | 18a (mismo agente para 18b y 18b2) | 18e, 18e2 |
| 18c | `plans/18c-fact-engine-checker.md` + `plans/18c2-fact-revalidation.md` (verificador contra el `job`; revalidar al regenerar y copiar, `fact_dropped`) | 18b2 (mismo agente para 18c y 18c2) | 18e, 18e2 |
| 18d | `plans/18d-fact-api-entry-options.md` (`GapOut.allowed_targets`, `entry_options`, `UserFactOut`, fuzz sin 500) | 18c2 | 18e, 18e2 |
| 18e | `plans/18e-missing-skills-panel.md` + `plans/18e2-fact-form-list-export.md` (panel, formulario, lista, confirmación; contra mocks) | 16f, 17e, contratos de 18a y 18d (mismo agente para 18e y 18e2) | 18b a 18d |
| 18f | `plans/18f-tests-docs.md` (e2e con proveedor falso, fugas, a11y, docs, pasada adversaria) | todos los 18 | ninguno (integración final) |
| 19 | `plans/19-parser-experience-in-other-sections.md` (esbozo, solo fuente de intención; se implementan 19a a 19d) | - | - |
| 19a | `plans/19a-promotion-detection.md` + `plans/19a2-promotion-rules.md` (`rewrite/promote.py` puro: zonas, bloques, reglas y vetos) | 16b (mismo agente para 19a y 19a2) | 18d a 18f |
| 19b | `plans/19b-model-integration.md` + `plans/19b2-trust-drafts-facts.md` (ids `p*`, `section_overrides`, `MODEL_VERSION`, puerta de confianza, `rewrite_outdated`) | 19a2, 18c2 (mismo agente para 19b y 19b2) | 18e, 18e2 |
| 19c | `plans/19c-engine-recency-export.md` (orden de recencia para recortes y LLM, encabezado, verificador, exportación) | 19b2 | 18e, 18e2 |
| 19d | `plans/19d-tests-docs.md` (corpus sintético positivo y negativo, no regresión del escaneo, e2e, docs) | 19c, 18d | ninguno |
| 19e | `plans/19e-optional-parser-level-variant.md` (**opcional, no implementar**: promoción también en el escaneo, `ENGINE_VERSION` 1.2.0, goldens caso por caso) | decisión del usuario | - |

Nota sobre los planes 13 a 15 (proveedores LLM seleccionables desde la página de Settings: Gemini, Claude, OpenAI, OpenRouter, Mistral, Groq, DeepSeek, xAI, Azure OpenAI, OpenAI-compatible genérico y Ollama): el proveedor por defecto sigue siendo `none` y en ese caso los reportes y los casos golden no cambian. Decisiones cerradas con el usuario: las claves de API viven **solo en variables de entorno** (`RESUMATCH_<PROVEEDOR>_API_KEY` en `.env`, modo 0600), sin cifrado, sin tabla de secretos y sin entrada de claves por la web; cambiar una clave exige reiniciar, cambiar de proveedor o modelo no; las copias de seguridad no contienen claves y al restaurar en otra máquina se reintroducen con `make configure-llm`; `host.docker.internal` (exactamente ese nombre) cuenta como destino local; presupuesto de 20 s por escaneo para remotos y 8 s para locales. Orden: 13a → (13a2 y 13b) → (13c, 14b y 15b en paralelo, con 14a contra mocks) → 15. Archivos compartidos: `backend/app/services/scan_service.py` (13b, 14b), `backend/app/db/models.py` (13b, 14b), `backend/app/api_schemas.py` y `backend/app/api/__init__.py` (13c), `backend/app/config.py` y `backend/app/main.py` (13b; excepción acordada a la regla de propiedad del plan 01), `frontend/src/strings.ts`, `api/hooks.ts`, `api/types.ts` y `mocks/handlers.ts` (14a, 14b), `Makefile`, `docker-compose.yml`, `.env.example`, `scripts/dev.sh` y `scripts/smoke.sh` (15b), `README.md` (15). La regla "todo debe funcionar sin red" se mantiene para el motor y los tests; la única excepción es la llamada al proveedor remoto que el usuario active de forma explícita y con consentimiento.

Nota sobre los planes 16 (generar una versión del CV adaptada a un escaneo; todo lo descrito está en alcance, sin partes aplazadas): regla dura del usuario, **sin datos inventados**. El texto generado solo puede salir de tres fuentes, todas visibles y rechazables en la revisión: (1) tramos del CV adjunto; (2) **implicaciones curadas** (16b3, 16b4): un archivo versionado `backend/app/nlp/data/implications.json` de relaciones dirigidas `implies` (niveles `strong`/`likely`) y `related` (nunca es evidencia); si el CV demuestra A y A implica B, B deja de ser carencia y puede mostrarse pegado a A (`Spring Boot (Java)`) o en la lista de skills, con un máximo de 2 saltos (ambos `strong`), nunca en dirección inversa, sin años, versiones ni niveles, y con su cadena de procedencia a la vista; el match rate del escaneo no da crédito por implicaciones; (3) **datos confirmados por el usuario** (16c2) mediante un formulario estructurado con validación y etiqueta propia. No hay edición libre del texto generado: solo aceptar o rechazar. El CV generado es **solo en inglés** (un CV en otro idioma se rechaza con `unsupported_language`), **conserva el orden** de secciones y de entradas del CV, y se exporta en **A4** por defecto (DOCX, TXT, Markdown y PDF con `reportlab` como extra `pdf`; `501` si falta). El motor por defecto es determinista y funciona sin LLM ni red; la reescritura con LLM (16d) se activa por borrador, exige un consentimiento propio para enviar el CV (distinto del de los planes 13 a 15), nunca envía datos de contacto, sustituye los nombres de empresa por marcadores que se restauran en local y no puede crear implicaciones. Todo borrador pasa por un verificador que cierra en fallo (16b2) y nada se exporta sin revisión. 16a y 16a2 son planes de **verificación y cierre**: otro agente ya está aplicando arreglos que se solapan; el implementador comprueba cada ítem contra el código real, implementa solo lo que falte, corrige el bug del componente `education` y concilia `ENGINE_VERSION` y los snapshots golden en un único salto. Orden: (16a y 16a2) → 16b → 16b3 + 16b4 → 16b2 → 16c → 16e → 16c2 → 16d → 16g, con 16e2 en paralelo desde que termina 16e y 16f contra mocks desde que existen los contratos de 16b2. Archivos compartidos: `backend/app/schemas/rewrite.py` (16b, 16b2, 16b3, 16c2), `backend/app/rewrite/checker.py` (16b2, 16c2), `backend/app/rewrite/config.py` (16b, 16c, 16e2), `backend/app/nlp/data/hard_skills.json` y `VERSION` (16a2, 16b4), `backend/app/db/models.py` (16e, 16c2, 16d), `backend/app/api/rewrites.py` y `services/rewrite_service.py` (16e, 16c2, 16d), `backend/app/api_schemas.py` y `backend/app/api/__init__.py` (16d, 16e), `backend/app/services/scan_service.py` (16e: parámetro `llm_record`), `backend/app/scoring/weights.py`, `scoring/rate.py`, `schemas/job.py` y `.agents/specs/01-contracts.md` (16a2, 16b), `backend/app/llm/_common.py`, `settings_store.py` y `logging_config.py` (16d), `backend/pyproject.toml` (16e2), `frontend/src/strings.ts`, `api/hooks.ts`, `api/types.ts`, `mocks/handlers.ts` y `routes.tsx` (16f; `features/report/ScoreBreakdownPanel.tsx` también 16a2), `e2e/fake-provider/server.mjs`, `README.md` y `docs/llm-providers.md` (16g).

Contenido de cada plan: 01 monorepo, herramientas, modelos compartidos y stubs; 02 SQLite, endpoints REST y orquestación; 03 parseo de PDF/DOCX/texto; 04 taxonomía y extracción de keywords del JD; 05 coincidencia y fórmula del match rate; 06 checks de searchability, recruiter tips y formato; 07 shell del frontend y página de subida/escaneo; 08 página del reporte; 09 historial y seguimiento; 10 corpus golden, e2e y cobertura; 11 hook LLM; 12 Docker, scripts, copias de seguridad y logs.

Los planes 03 a 06 son **bibliotecas puras de Python** (sin FastAPI ni DB): reciben y devuelven los modelos Pydantic de `backend/app/schemas/`. El plan 01 crea esos modelos como parte del andamiaje, de modo que todos compilen contra los mismos tipos desde el primer día. El plan 02 implementa `scan_service`, que llama a las funciones de 03 a 06; mientras no existan, el plan 01 deja *stubs* deterministas con la misma firma.

### Orden recomendado

- Ola 0: plan 01 (un agente).
- Ola 1 (en paralelo): 02, 03, 04, 07.
- Ola 2 (en paralelo): 05, 06, 08, 09, 12.
- Ola 3: 10. Opcional: 11.

Archivos compartidos con más de un plan (coordinar para evitar conflictos): `Makefile` y `README.md` de la raíz (01, 10, 12), `backend/app/api/__init__.py` (02, 09), `backend/app/services/scan_service.py` (02, 11), `frontend/src/strings.ts` (07, 08, 09), los Dockerfile y `docker-compose.yml` (01, 12).

### Reglas para los agentes implementadores

- No cambiar firmas públicas ni esquemas de `specs/01-contracts.md` sin actualizar ese archivo y avisar en el PR.
- Cada plan solo toca los archivos listados en su sección "Archivos". Los archivos compartidos (`schemas/`, `config.py`) son propiedad del plan 01.
- Todo debe funcionar sin red. Prohibido descargar modelos o llamar APIs en tiempo de ejecución.
- No copiar textos, logos, CSS ni código de Jobscan. La interfaz es propia; los nombres de marca no se usan (nombre de trabajo del producto: **ResuMatch**).
- Código, identificadores y mensajes de API en inglés. Los textos de UI en inglés (un único archivo de strings para poder traducir después).

## Glosario

| Término | Significado |
|---|---|
| Scan | Una comparación de un CV contra una descripción de puesto. Produce un `ScanReport` |
| JD | Job description: texto de la oferta |
| Match rate | Entero 0 a 100 que resume la coincidencia CV/JD |
| Hard skill | Habilidad técnica o herramienta verificable (p. ej. `python`, `sql`, `project management`) |
| Soft skill | Habilidad interpersonal (p. ej. `leadership`, `communication`) |
| Other keyword | Término frecuente del JD que no está en la taxonomía de skills |
| Taxonomy | Diccionarios JSON locales de skills, sinónimos, títulos, grados |
| Canonical | Forma normalizada de un skill; sus variantes se llaman `aliases` |
| Searchability | Grupo de checks sobre si un ATS puede leer y localizar datos clave del CV |
| Recruiter tips | Checks de calidad que NO afectan el match rate (palabras, resultados medibles, tono) |
| Formatting | Checks de formato del archivo (fuentes, tablas, columnas, imágenes). Solo para archivos subidos |
| ParsedDocument | Resultado normalizado del parseo de un CV |
| Check | Verificación individual con `status` `pass`, `warn`, `fail` o `info` |

## Investigación y uso de REA

Fuentes: solo páginas públicas de Jobscan (tutorial, página del resume checker, artículo sobre el match rate recomendado, transcripción del video del match report) y reseñas de terceros. No se accedió a zonas con login ni se copió código o recursos.

Hechos públicos que guían el diseño:

- Factores del match rate, en orden de prioridad: hard skills, nivel educativo (solo si el JD pide un grado avanzado), título del puesto, soft skills, otras palabras clave.
- El conteo de palabras y los resultados medibles no afectan el match rate.
- Cada skill se muestra con su frecuencia en el JD y en el CV; la frecuencia influye.
- Objetivo recomendado: 75 % o más (80 % como punto óptimo). Marcadores de escala en 0, 50, 75, 100.
- El usuario puede excluir un skill irrelevante y el match rate se recalcula sin penalizarlo.
- Los checks de formato solo aplican a archivos subidos (PDF o DOCX), no a texto pegado.
- Cada escaneo se guarda en un historial con estado de postulación (Saved, Applied, Interviewing, Offer).

Jobscan **no publica** fórmula ni pesos. Los pesos y umbrales de `plans/05` y `plans/06` son diseño propio, calibrados para respetar el orden de prioridad publicado. Están centralizados en un archivo de configuración para poder ajustarlos.

**REA (https://github.com/morluto/rea)**: se clonó en el scratchpad de la sesión (fuera del proyecto) y se leyó su README y el índice de `docs/`. Es un servidor MCP y CLI (`npx rea-agents ...`) para analizar software local sin código fuente: binarios nativos, apps JavaScript/Electron, .NET, APK, firmware, y sesiones web o de red grabadas. **No se ejecutó ni se instaló**, por tres motivos:

1. La lógica de puntuación de Jobscan corre en sus servidores; no hay un artefacto local que descompilar.
2. El reporte está detrás de login. Analizar el bundle o tráfico autenticado excede "comportamiento públicamente visible".
3. Su instalación (`npx rea-agents setup`) modifica la configuración del agente, lo cual no fue autorizado.

Si más adelante el usuario quiere afinar la paridad, la vía compatible con REA es: grabar con su propia cuenta una sesión (traza de Playwright o HAR) de un escaneo real y analizarla con REA (`docs/playwright-traces.md`, `docs/javascript-route-inventory.md` en ese repo) para comparar nombres de checks y forma del reporte. Eso queda como pregunta abierta, no como requisito.

## Preguntas abiertas y supuestos

Ver la sección final de `specs/00-overview.md`.

## Decisiones cerradas del plan 16 (2026-12-22, mandan sobre el texto de los planes si hay conflicto)

1. **GitHub/GitLab/Bitbucket → Git** se queda como alias solo del lado del CV (`resume_credit_aliases`, ya implementado). NO se modela como implicación; 16a2 D5 se interpreta así.
2. **Orden**: no se reordenan secciones ni entradas de experiencia. Dentro de una entrada las viñetas, y dentro de su grupo los skills, sí se pueden reordenar (rechazable en la revisión).
3. **Education**: no es un bug. Un componente `applicable=false` (la oferta no pide estudios) es correcto. Ampliar la puntuación a `bachelor`/`associate` SOLO cuando la oferta lo exija expresamente; entra en la única regeneración de goldens de 16a2.
4. **Implicaciones en el reporte normal**: no se muestran; `implied` vive solo en el generador (no cambia el contrato de `ScanReport`).
5. **Nivel `likely` de implicaciones**: desactivado por defecto (solo `strong`); activarlo es una opción explícita.
6. **Canónicos nuevos de 16b4**: se acepta una segunda regeneración de goldens por el cambio de `nlp/data/VERSION`, sin tocar `ENGINE_VERSION`.
7. Fase posterior al MVP; CV generado solo en inglés; página A4; el CV del usuario nunca se copia al repositorio.

## Decisiones plan 17 (2026-12-24)

Origen: tras probar el generador, el usuario vio que el reporte recomienda añadir ubicación, ajustar el número de palabras y bajar de tres páginas, y que el CV generado ni lo arregla ni lo menciona. Solo cambia el generador: el motor de escaneo, `ENGINE_VERSION` y los goldens del escaneo quedan intactos.

1. **Ubicación**: único dato de contacto que el usuario puede atestar. Ciudad + estado (2 letras) o país de la lista cerrada del parser; sin calle, código postal ni texto libre. Op nuevo `user_contact`, máximo uno por borrador, solo si el CV no tiene ya dirección, guardado en `rewrites.user_location_json`, nunca enviado a un LLM, visible en la confirmación previa a exportar. Correo, teléfono y enlaces siguen siendo imposibles de añadir.
2. **Palabras**: solo se quitan viñetas (nunca entradas, cabeceras, educación, certificaciones, resumen, skills ni datos del usuario) sin skill del JD y sin cifras, de la entrada más antigua a la más reciente, dejando al menos 2 por entrada. Cada baja es un `drop` pendiente. Si no se llega al rango se dice; no se fuerza. Por debajo de 400 palabras solo se informa.
3. **Páginas**: estimador propio conservador (anchos de Helvetica, validado contra el PDF real). Primero densidad compacta (10,5 pt, márgenes de 15 mm; nunca menos de 10 pt ni de 12,7 mm) como cambio `c_density` rechazable; después el mismo recorte de viñetas. Siempre se rotula como estimación.
4. **Panel "Report recommendations"**: `RewriteOut.report_items` cubre los 21 checks; cada aviso `warn`/`fail` queda como `fixed`, `proposed`, `needs_input` o `cannot_fix`. "Arreglado" se comprueba re-ejecutando el check sobre el borrador.
5. **Orden**: (17a → 17a2), 17b y 17c en paralelo → 17c2 → 17d (+17d2) → 17f; 17e contra mocks desde que existen los contratos. Archivos compartidos: `backend/app/rewrite/engine.py`, `types.py`, `config.py` (17a, 17b, 17c2), `schemas/rewrite.py` y `rewrite/checker.py` (17a), `check_structure.py` (17a, 17c2), `rewrite/length.py` (17b, 17c2), `rewrite/export/docx.py` y `pdf.py` (17c, 17c2), `rewrite_api_schemas.py`, `services/rewrite_store.py`, `rewrite_service.py`, `rewrite_decisions.py` (17a2, 17d), `db/models.py` y `db/session.py` (17a2), `frontend/src/strings.ts`, `api/rewriteTypes.ts`, `mocks/handlers.ts` (17e).
6. **Pendientes del usuario** (con valor por defecto ya escrito en los planes): región como lista cerrada frente a texto libre (defecto: lista cerrada); recorte activado por defecto (defecto: sí, todo pendiente de revisión); mínimo de viñetas por entrada (defecto: 2); permitir además correo/teléfono/LinkedIn atestados (defecto: no).

### Decisiones abiertas del plan 17, cerradas por el usuario (2026-12-24)
Se aceptan los valores por defecto de los planes: (1) región como lista cerrada; (2) recorte de longitud activo por defecto, con cada recorte pendiente de revisión; (3) mínimo 2 viñetas por entrada; (4) no se permiten correo, teléfono ni LinkedIn confirmados por el usuario (quedan `cannot_fix`); (5) si el re-escaneo cuenta más páginas que la estimación, no se toca el parser y se registra un `xfail` documentado.

### Decisiones del plan 18, cerradas por el usuario (2026-12-25)
Propósito: el usuario posee hard skills que el JD pide y su CV no menciona; quiere poder declararlas indicando a qué experiencia pertenecen, y que entren al CV mejorado como dato suyo atestiguado (no inventado). Se aceptan los valores recomendados de la revisión: soft skills solo como viñeta; máximo 3 experiencias por skill; la experiencia NO se imprime junto al skill en la sección de skills (la ruta visible es la viñeta dentro de esa experiencia); palabras `other` no confirmables; skills extraídos por IA confirmables como `skills` con el filtro anti-texto-peligroso (R1); implicados siguen confirmables; hechos antiguos sin experiencia se conservan con `needs_entry` y no se copian; hecho cuya entrada cambió al regenerar se descarta con `fact_dropped`; `canonical` se mantiene en logs; el arreglo del parser ("Additional Information" / empleo actual) va como plan 19 aparte.

Nota sobre los planes 18 (reescritura de `plans/18-confirm-missing-skills.md`, que queda como fuente de intención y no se implementa directamente): orden 18a → 18b → 18b2 → 18c → 18c2 → 18d, con 18e → 18e2 en paralelo desde que 18a fija los contratos, y 18f al final. Cambio incompatible deliberado: en los datos del usuario `entry_id` pasa a `entry_ids` (solo `UserFactIn`/`UserFact`; `DraftItem.entry_id` y `SourceSpan.entry_id` no cambian). `fact_eligible` se conserva como `len(allowed_targets) > 0`. Sin DDL (sigue `rewrites.user_facts_json`); `ENGINE_VERSION` y goldens intactos. Archivos compartidos: `backend/app/schemas/rewrite.py` (18a), `rewrite/user_facts.py` (18a, 18b2), `rewrite/user_items.py` y `rewrite/checker.py` (18a, 18c), `rewrite/entry_fp.py` (18a, 18d), `services/rewrite_service.py` (18b2, 18c2, 18d), `services/rewrite_facts.py` (18b2, 18c2, 18d), `services/rewrite_store.py` y `rewrite_api_schemas.py` (18d), `llm/merge.py` (18b), `frontend/src/strings.ts`, `api/rewriteTypes.ts`, `pages/RewritePage.tsx` y `mocks/rewrite*.ts` (18e, 18e2), `e2e/fake-provider/server.mjs` y `docs/resume-generation.md` (18f). Decisión añadida por el redactor (revisable): si al regenerar la entrada es la misma pero cambió de posición (huella idéntica y única), el dato se conserva reasignando el `id`; solo se descarta si la entrada cambió o es ambigua.

### Decisiones abiertas del plan 18, cerradas por el usuario (2026-12-25)
Se aceptan las cinco: (1) entrada movida pero idéntica al regenerar: se conserva el hecho con el id remapeado si la huella es idéntica y única; se descarta si la entrada cambió o es ambigua; (2) no se persisten `aliases` (se recalculan desde el `job`; `display` solo para mostrar); (3) skills de IA con versión (`Java 17`) no son confirmables, formas pegadas (`s3`, `k8s`, `oauth2`) sí; (4) duplicados y soft-en-skills antiguos se cargan y muestran en su borrador pero se descartan al copiarlos; (5) el plan 19 (parser: empleo bajo encabezado desconocido) se desarrolla completo y se implementa justo después del 18c2; un bloque con forma de empleo (rango de fechas y al menos una viñeta) bajo un encabezado desconocido pasa a experiencia automáticamente.

### Nota sobre los planes 19 (2026-12-25)
Orden: 19a → 19a2 → 19b → 19b2 → 19c → 19d, justo después de 18c2. La promoción vive solo en el generador (`backend/app/rewrite/`): no se tocan `parsing/`, `checks/`, `ENGINE_VERSION` ni los goldens del escaneo; los borradores antiguos se marcan `rewrite_outdated` por `ResumeModel.model_version`. El empleo promovido se queda en su sitio (regla 16.2) con id `p*`; las entradas existentes conservan su id. Archivos compartidos con el 18: `schemas/rewrite.py`, `services/rewrite_store.py`, `rewrite_service.py`, `frontend/src/strings.ts`; con el 17: `rewrite/length.py`, `builder.py`, `config.py`. Decisiones abiertas (valor por defecto ya escrito): D1 promover también en el escaneo con salto de `ENGINE_VERSION` (defecto: no; ver 19e); D2 exigir siempre una palabra de cargo para promover (defecto: no en una columna, sí en varias columnas); D3 partir una sección mixta en `Experience` + encabezado original al exportar (defecto: no; solo se renombra a `Experience` si la sección contiene únicamente empleos); D4 promover bajo encabezados de voluntariado/proyectos (defecto: no).

### Decisiones abiertas del plan 19, cerradas por el usuario (2026-12-25)
Se aceptan las cuatro: D1 no promover también en el escaneo (19e queda opcional, no se implementa); D2 no exigir palabra de título en una columna y sí en varias columnas; D3 no dividir una sección mixta al exportar (el encabezado pasa a `Experience` solo si la sección contiene únicamente empleos); D4 no promover bajo encabezados de voluntariado o proyectos.
