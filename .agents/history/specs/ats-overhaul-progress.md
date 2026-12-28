---
status: archived
archived_at: 2026-12-27
---

# ATS Overhaul — Progress Log

Spec: [ats-resume-tailoring-overhaul-spec.md](ats-resume-tailoring-overhaul-spec.md)
Purpose: if work stops unexpectedly, read this file first to resume.

## Cómo retomar

El último registro está al final. Si se necesita delegar de nuevo, usar subagentes Luna por indicación del usuario. Los identificadores de Orca que aparecen más abajo pertenecen a sesiones anteriores.

Desde la raíz del proyecto, con las dependencias ya instaladas, ejecutar

```sh
(cd backend && .venv/bin/pytest tests -q -ra && .venv/bin/pytest tests/perf --perf -q)
(cd backend && .venv/bin/ruff check app tests && .venv/bin/ruff format --check app tests && .venv/bin/mypy app)
(cd frontend && npm exec --yes --package=node@18 -- node node_modules/vitest/vitest.mjs run)
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Despliegue Docker

Compose monta únicamente los datos. Python se copia a la imagen y Vite genera el paquete estático de Nginx al construir. Un reinicio reutiliza esas copias. Para desplegar cambios y comprobar el backend directamente y a través del frontend, ejecutar

```sh
docker compose up -d --build --force-recreate --wait backend frontend
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:5173/api/v1/health
```

## Estado histórico antes de retomar
| Phase | Status | Notes |
|---|---|---|
| 1 Parsing / dates / headers / tech stack / v3 schema | Done (Neon run T1) | |
| 2 Canonical order, skills, summary anti-stuffing | Done (in T3 code, before crash) | |
| 3 Hygiene, typos, inverted metric, relevance | Done (`hygiene.py`, `relevance.py`) | |
| 4A LLM adapters, OpenRouter fallback, useAi UI | Done (Neon run T2) | |
| 4B Verifier, redact, effective | Done | |
| 4C llm_prompt / llm_step / rewrite_service rebuild | Partial (uncommitted edits, needs review + tests) | `test_llm_polish_and_rebuild.py` missing |
| 5 DOCX/PDF/TXT layout | Done (Neon run T4) | |
| 6 Legacy test reconciliation + new suites + docs | Partial (64 failures left) | W1/W2/W3 running |
| Docker rebuild + verify | Pending | |

## Estado actual
Ver el último registro al final del archivo.

## Log
- 2026-12-26 18:20 — Audit: 1807 passed / 331 failed. Failures were legacy assertions (spec table 5.3):
  `draft_helpers.py` missing new roles (117), canonical order / reverse-chrono order, `model_version == 3`,
  template words (`Professional`, `Core strengths`), 10.5/15 mm vs 10/12.7 mm density, snapshots,
  security tests for `polish_user_facts`. Frontend: lint + typecheck OK; vitest only fails without
  `--localstorage-file` (environment, not code) plus 2 `ScanPage.test.tsx` failures to check.
- 2026-12-26 18:25 — 3 in-process subagents started on wrong model (Gemini Carbon); stopped at 18:40
  on user request. They left partial edits: `llm_prompt.py`, `llm_step.py`, `rewrite_service.py`,
  `report_items.py`, many legacy tests, `docs/resume-generation.md`, and new files
  `test_ats_overhaul_benchmark.py`, `test_roundtrip_idempotency.py`, `test_skills_and_summary_hygiene.py`.
  These must be reviewed by the Sonnet workers, not assumed correct.
- 2026-12-26 18:41 — Switching to Orca workers on Claude Sonnet 5.5. Re-running backend suite to get
  the new baseline.
- 2026-12-26 18:46 — New baseline: 2085 passed / 64 failed. Started 3 Sonnet workers (Orca run
  `run_afead6d62af8`, agent `antigravity`, model `claude-sonnet-5-5`), specs saved in the conversation
  scratch dir (`scratch/w1.md`, `w2.md`, `w3.md`):
  - W1 `task_13a7f745bdbb` / `ctx_508ceb6e872c`: density, page estimate, plan17 drops/roundtrip (~48 tests).
  - W2 `task_d52cfe797bac` / `ctx_ffa1c74fdb0f`: review llm_prompt/llm_step/rewrite_service, security leak
    tests, llm API tests, new `test_llm_polish_and_rebuild.py`.
  - W3 `task_93ae55df2e0d` / `ctx_2d39aba7e6ba`: review new suites (hygiene, roundtrip, benchmark), scan
    snapshot refresh, `docs/resume-generation.md`.
  If interrupted: `orca orchestration task-list --environment local --run run_afead6d62af8` and
  `orca orchestration worker-read --dispatch <ctx>`; retry with `worker-start --task <task> --retry-of <ctx>`.
- Next after workers: full backend + frontend tests, ruff, mypy, then Docker rebuild (see top).

## Reanudación con GPT-6.2 Sol — 2026-12-26
- Se conserva el árbol sin confirmar. Hay cambios en las seis fases. Tres subagentes Sol revisan fases 1–3, 4 y 5–6. El registro de Orca de arriba es histórico.
- Compose muestra backend y frontend activos desde hace 21 horas. Solo /data está montado. Los Dockerfiles copian app y dist en las imágenes. Pendiente reconstruir y recrear ambos servicios y comparar los archivos servidos con la compilación.

- Frontend con Node 18 (versión del Dockerfile) pasó 205/205. Node 26 falla en dos pruebas multipart de MSW. Para repetir con Node 18 usar `cd frontend && npm exec --yes --package=node@18 -- node node_modules/vitest/vitest.mjs run`.
- Ajustadas pruebas de orden cronológico y densidad. Las muestras de 5–6 empleos ya caben sin compactar tras los recortes. Con 10 se verifican aceptación y rechazo reales, exportación y aplicación. Pasan los tres casos HTTP. Actualizados aviso de consentimiento y documentación. Pendiente repetir suites tras integración.
- Primera corrida backend de esta reanudación dio 63 fallos, 2087 aprobadas, 4 omitidas, 3 xfail. Los fallos se concentraron en API, benchmark, densidad, orden, snapshots y privacidad. Se revisaron 67 huellas de scan y se actualizaron 33 sin cambios de puntuaciones ni estados. Los 14 golden no tuvieron diff.
- Cerrado un fallo de migración. La API advertía sobre versiones antiguas pero permitía editar cuando la estructura coincidía. Ahora exige regenerar v1/v2 para decidir, exportar o añadir hechos. Pasan las 4 pruebas de test_rewrite_promoted_outdated.py.
- Segunda ejecución frontend con textos definitivos en Node 18 pasó 205/205. Lint y build correctos. Imagen frontend construida. Se excluyen archivos de respaldo .bak y .backup del contexto Docker de backend. Aún falta recrear los servicios.
- Cambio solicitado por el usuario. Se detuvieron los tres agentes Sol y se pasó el relevo a GPT-6 Luna en estructura e higiene, IA y privacidad, exportación y benchmark. Continuar con Luna si se interrumpe.
- La migración también concilia fechas abiertas Currently / Present solo al identificar una entrada única. Se validaron 9 casos de cabeceras y migración.
- Luna verificó exportación y benchmark, agrupación de habilidades e higiene de declaraciones, privacidad y conservación de ediciones. Las pruebas focalizadas pasaron. Se corrigió un caso adicional en vista previa, estimación, exportación y aplicación de CV. Rechazar el pulido de una declaración restaura su texto confirmado. Pasan la regresión unitaria y la prueba HTTP hasta el CV aplicado.
- Ruff y formato pasan en el backend, mypy pasa en 151 módulos. Pendiente suite final y recrear contenedores.
- Las dos imágenes se construyeron correctamente. Probada la imagen nueva de backend en un contenedor efímero sin red ni volumen de datos del proyecto. Modelo v3, dos experiencias y cuatro exportaciones válidas. Al releer DOCX y PDF se conservan las dos experiencias.

- Despliegue realizado con las imágenes nuevas mediante `docker compose up -d --force-recreate --wait --no-build backend frontend` después de construir ambos servicios por separado. Backend saludable y Nginx activo. Health directo y por proxy devuelve `status=ok`. Comparación SHA-256 de 163 archivos Python/JSON del backend y comparación byte a byte por HTTP de los 14 archivos de frontend/dist correctas. Se conservó ./data.
- Pasaron las 4 pruebas opcionales de rendimiento con `--perf`. Se espera la última suite completa que incluye las regresiones nuevas.

## Cierre de implementación y despliegue — 2026-12-26

Se completaron las seis fases y se verificaron ambos contenedores. La suite final de backend terminó con 2162 pruebas aprobadas y cero fallos inesperados. Las cuatro omitidas pasaron por separado con --perf. Permanecen tres xfail preexistentes por el conteo de páginas de DOCX al releerlo y la clasificación ambigua de proyectos o certificaciones con fechas y viñetas como empleos. Queda una advertencia de deprecación Starlette/httpx. Frontend pasó 205 pruebas con Node 18. Las pruebas de IA usaron proveedores simulados. No se hizo commit ni se eliminaron los archivos de depuración y respaldos previos.

Para probar el flujo desde la interfaz abrir http://127.0.0.1:5173 y regenerar los borradores anteriores a v3 antes de editarlos o exportarlos.

## Corrección de generación tras configurar Terra

Se reprodujo un 422 con el scan afectado en modo local y sin llamar al proveedor. La verificación inicial contaba dos alias de la misma habilidad dentro de una sola entrada como duplicado. El verificador ahora cuenta una vez por entrada para detectar duplicados entre entradas. El límite total de apariciones se conserva y las repeticiones nuevas dentro de una entrada quedan sujetas al límite de su fuente. El borrador original volvió a pasar la verificación y pasan las 14 pruebas enfocadas. Despliegue backend y suite completa en curso.
- Backend reconstruido y recreado. El mismo scan pasó la verificación dentro del contenedor actualizado sin llamar a Terra. El endpoint de salud respondió por el backend y por Nginx. Suite completa del backend sin fallos inesperados y Ruff y mypy correctos.

## Errores de guardado en Docker

Los guardados del borrador devolvían HTTP 500 por errores intermitentes de SQLite. La base pasó la comprobación de integridad dentro del contenedor y se guardó un respaldo verificado en `backups/jobscan-before-journal-20261226.db`. Compose usará el journal de reversión DELETE por defecto para el volumen compartido y la ejecución nativa mantiene WAL. En una copia aislada del respaldo se guardaron tres decisiones del borrador afectado sin modificar el original. La interfaz distingue ahora un fallo HTTP 5xx de una conexión fallida. Falta verificar el despliegue.
- Imágenes reconstruidas y servicios recreados. Confirmado `journal_mode=delete`, `integrity_check=ok` y HTTP 200 para el borrador a través de Nginx. Pasaron 221 pruebas de API y base de datos y 205 pruebas de frontend. El borrador original quedó disponible con sus decisiones guardadas.
