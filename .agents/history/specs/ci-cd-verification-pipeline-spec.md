---
status: archived
created: 2026-12-27
archived_at: 2026-12-27
scope: fullstack
ci_pipelines:
  - docs
  - backend
  - frontend
  - fullstack-docker
ci_test_targets:
  - scripts/ci.sh
  - scripts/smoke.sh
requires_docker_smoke: true
---

# Especificación: Automatización CI/CD de verificaciones y skill `ci-pipeline-verification`

**Estado:** implementada y archivada (2026-12-27, PR #2, `ref=d758b49`, GitHub Actions run `52199285156` — 8/8 checks PASS).

## 1. Problema y motivación

Actualmente, al implementar especificaciones como [logging-observability-spec.md](../history/specs/logging-observability-spec.md), los agentes y subagentes AI ejecutan directamente en sus turnos:

1. **Suites de pruebas, linters y cobertura ad-hoc** (`pytest`, `ruff`, `mypy`, `vitest`, `eslint`, `tsc`), ingiriendo salidas extensas en el contexto en cada iteración de corrección.
2. **Reconstrucciones Docker y verificación manual** descritas en [docker-rebuild-after-changes/SKILL.md](../../skills/docker-rebuild-after-changes/SKILL.md) (`lsof -i :8000`, `docker compose up -d --build --force-recreate`, `docker compose ps`, `curl` a `:8000/api/v1/health` y `:5173`, `docker compose logs --tail=50`), lo que consume tokens en logs de build/arranque y falla cuando el sandbox del agente no tiene acceso al daemon de Docker.
3. **Verificación heterogénea por deriva entre `Makefile`, `scripts/ci.sh` y `scripts/smoke.sh`**:
   - `make lint` omite `ruff format --check .`; `scripts/ci.sh` omite `scripts/check_implications.py` (`check-data`) y relaja `build_context_index.py` a `--warn-only` (mientras `make check-context` es estricto).
   - `Makefile` usa `npm run test:coverage` y `scripts/ci.sh` usa `npm test -- --coverage`.
   - `make e2e` y `scripts/ci.sh` ejecutan incondicionalmente `npm ci` y `npx playwright install chromium` (rompen ejecución offline y añaden latencia).
   - `scripts/smoke.sh` construye y reinicia el stack por defecto montando `./data:/data`, dejando registros sintéticos en `./data/jobscan.db`, sin verificar el ID exacto tras reinicio, sin comprobar el frontend (`:5173`) y validando fugas de API keys solo contra `os.environ` del host (no las cargadas vía `.env` dentro del contenedor).
   - No existen workflows en `.github/workflows/` pese a que el repositorio está alojado en GitHub (`origin`) y `gh` CLI está disponible.
4. **Specs sin contrato de verificación declarativo**: los specs actuales (p. ej. `logging-observability-spec.md`) prescriben en prosa *"ejecutar suites X, Y, Z y comprobaciones de lint pertinentes"* y *"documentar evidencia"* sin definir qué pipeline valida el spec ni un formato compacto de resultado.

**Objetivo:** trasladar pruebas, lint, cobertura, build Docker, smoke y E2E a pipelines CI/CD deterministas (locales y en GitHub Actions) con salida compacta, e introducir el skill `ci-pipeline-verification` y ajustes a `create-project-spec` para que los agentes deleguen la verificación al pipeline correspondiente en lugar de gastar tokens ejecutándola e inspeccionándola manualmente.

---

## 2. Principios y restricciones

- **Offline-first y sin telemetría:** las pruebas unitarias, estáticas y de cobertura deben ejecutarse 100% offline. La instalación de dependencias y navegadores (`npm ci`, `playwright install`) se separa de la fase de verificación. El LLM permanece desactivado por defecto en CI.
- **Paridad local ↔ remoto:** GitHub Actions y la ejecución local invocan exactamente los mismos scripts y etapas; un fallo en CI debe reproducirse con el mismo comando local.
- **Presupuesto mínimo de tokens (anti-log-bloat):** toda invocación de verificación devuelve un resumen estructurado y acotado (**≤ ~2 KB / ~40 líneas**). Los logs completos se escriben a disco (gitignored) o artifacts de CI y solo se consultan de forma quirúrgica si el extracto de fallo no basta.
- **Aislamiento de datos y secretos:** ninguna verificación automatizada (smoke o E2E) puede mutar `./data/jobscan.db` ni exponer claves de `.env`.
- **Un único dueño de verificación por tarea:** coherente con `project-context`, `docker-rebuild-after-changes` y `archive-spec`, el coordinador (o un único delegado) ejecuta el gate final; no se duplican ejecuciones por colaborador.
- **Compatibilidad con `subagent-two-turn-limit`:** lanzar o consultar un pipeline debe requerir **1 tool call** (sin bucles de polling multi-turno).

---

## 3. Arquitectura de pipelines CI/CD

### 3.1. Tiers de verificación deterministas

Se reorganiza la verificación en cuatro tiers acumulables o seleccionables por alcance:

| Tier / Pipeline | Alcance | Comprobaciones incluidas | Offline |
| --- | --- | --- | --- |
| `docs` (Tier 0) | `.agents/**`, `*.md` | Preflight de entorno, `scripts/check_implications.py`, `backend/.venv/bin/python scripts/build_context_index.py --check` (estricto en gate final; `--warn-only` solo si se solicita explícitamente en iteración intermedia) | Sí |
| `fast` (Tier 1) | Cambios rápidos de código | Backend: `ruff check .`, `ruff format --check .`, `mypy app`. Frontend: `npm run lint`, `npm run typecheck` | Sí |
| `backend` (Tier 1B+2B) | `backend/**` | Lint/format/typecheck backend + `pytest --cov=app` (escribiendo `coverage.json` en directorio temporal/gitignored, no en `backend/`) + `scripts/check_backend_coverage.py` + `check_implications.py` | Sí |
| `frontend` (Tier 1F+2F) | `frontend/**` | `npm run lint`, `npm run typecheck`, `npm run test:coverage`, `npm run build` | Sí |
| `fullstack-docker` (Tier 3) | `backend/**` + `frontend/**`, `Dockerfile*`, `docker-compose*.yml`, `scripts/smoke.sh`, o spec con `requires_docker_smoke: true` | `backend` + `frontend` + build/arranque aislado con Docker Compose + `smoke.sh` fortalecido + Playwright E2E (*run-only*, sin `npm ci` ni descarga de Chromium) + `docs` (`--check`) | Sí (con caché/deps preinstaladas) |

### 3.2. Runner unificado y contrato de salida compacta

Se añade un adaptador único (`scripts/verify_ci.py`, respaldado por `scripts/ci.sh` y `scripts/verify-stack.sh`) invocable tanto por humanos como por agentes y GitHub Actions:

```bash
scripts/verify_ci.py --pipeline <docs|fast|backend|frontend|fullstack-docker> \
                     [--mode auto|remote|local] \
                     [--targets <pytest-or-vitest-paths>] \
                     [--fail-fast | --keep-going] \
                     [--format json|text]
```

**Reglas del runner:**
1. **`--keep-going` por defecto en verificaciones de cierre:** recopila fallos de backend, frontend, datos y contexto en una sola corrida para evitar múltiples ciclos de reintento del agente. `--fail-fast` queda disponible para iteraciones rápidas.
2. **Códigos de salida deterministas:**
   - `0`: todas las etapas del pipeline pasaron.
   - `1`: fallo de verificación (lint, tipos, tests, cobertura, smoke, E2E o índice de contexto).
   - `2`: error de entorno/prerequisito (p. ej. falta `backend/.venv`, Chromium no instalado, Docker no disponible en el host/sandbox, o `gh` sin autenticar en modo `remote`). Distingue bloqueos de entorno de defectos de código.
3. **Captura de logs fuera de stdout:** la salida cruda de cada etapa se redirige a `.ci-logs/<run-id>/<step>.log` (añadido a `.gitignore`).
4. **Esquema de salida compacta (JSON o tabla de ≤ 40 líneas):**
   ```json
   {
     "pipeline": "backend",
     "mode": "local",
     "status": "fail",
     "ref": "abc1234",
     "duration_s": 14.2,
     "steps": [
       {"name": "ruff", "status": "pass", "duration_s": 0.6, "exit_code": 0},
       {"name": "mypy", "status": "pass", "duration_s": 2.1, "exit_code": 0},
       {
         "name": "pytest",
         "status": "fail",
         "duration_s": 11.5,
         "exit_code": 1,
         "summary": {"passed": 142, "failed": 1, "skipped": 0, "coverage_pct": 84.3},
         "failures": [
           {
             "id": "tests/test_logging.py::test_no_pii_in_debug",
             "excerpt": "AssertionError: canary 'SECRET_CV' found in caplog"
           }
         ],
         "log_path": ".ci-logs/20261227-151000/pytest.log"
       }
     ]
   }
   ```
   - **En éxito:** no incluye `failures` ni trazas; cada paso ocupa una línea.
   - **En fallo:** incluye únicamente IDs de tests/checks fallidos y un extracto acotado (máx. 15–20 líneas por fallo, tope total ~2 KB) más `log_path` o URL del run remoto.
5. **Timeouts por etapa:** evita procesos colgados que bloqueen una sesión de agente.

### 3.3. Automatización de Docker, Smoke y E2E (`docker-compose.ci.yml` y `scripts/verify-stack.sh`)

Para eliminar la orquestación manual de Docker y corregir las trampas operativas detectadas:

1. **Aislamiento de datos y entorno (`docker-compose.ci.yml`):**
   - Usa un `COMPOSE_PROJECT_NAME` único por corrida (p. ej. `resumatch-ci-<run-id>`).
   - Sobrescribe `backend.volumes` (Compose v2 `!override`) hacia un volumen nombrado efímero en lugar de `./data:/data`. Esto protege `./data/jobscan.db` y elimina el fallo de permisos `root:root` vs `uid 1000` (`useradd --uid 1000 app` en `backend/Dockerfile`).
   - Neutraliza `env_file: .env` en modo aislado para que claves locales no contaminen pruebas de CI.
   - Elige puertos loopback efímeros disponibles para `BACKEND_PORT` y `FRONTEND_PORT` (ya soportados por `docker-compose.yml` en puertos y `RESUMATCH_CORS_ORIGINS`), eliminando colisiones con un `uvicorn` local en `:8000` durante verificaciones.
   - Siempre ejecuta `docker compose down -v --remove-orphans` en `trap EXIT` para no dejar contenedores ni volúmenes huérfanos.
2. **Dos modos en `scripts/verify-stack.sh`:**
   - `--isolated` (usado por CI y `ci-pipeline-verification`): proyecto/volumen/puertos efímeros, `DOCKER_BUILDKIT=1`, healthcheck backend + HTTP 200 frontend + `smoke.sh` fortalecido + teardown automático.
   - `--rebuild` (solo para refrescar el stack Docker local vivo del usuario): lockfile para evitar rebuilds duplicados, pre-creación/chequeo de permisos de `./data`, inspección de conflicto en `:8000` (distinguiendo el propio contenedor Compose, un proceso ajeno —falla rápido sin matar— y `uvicorn` nativo —solo se detiene bajo flag explícito autorizado `--kill-uvicorn`—), `docker compose up -d --build --force-recreate`, verificación de `:8000/api/v1/health` y `:5173`, y salida compacta.
3. **Fortalecimiento de `scripts/smoke.sh`:**
   - Capturar el `scan_id` creado en `POST /scans` y verificar tras `docker compose restart` que **ese mismo `scan_id`** persiste (no solo `len(items) >= 1`).
   - Verificar también `curl -fsSI http://127.0.0.1:${FRONTEND_PORT:-5173}` (HTTP 200).
   - Validar que `GET /api/v1/settings/llm` no exponga claves configuradas tanto en el entorno del host como en las variables inyectadas al contenedor.
   - En fallo de `wait_health`, emitir resumen acotado (`docker compose ps` + `--tail=40` del servicio fallido) al digest y guardar el log completo en `.ci-logs/`.
4. **Playwright E2E (`e2e/playwright.config.ts`):**
   - `playwright.config.ts` ya soporta `E2E_BASE_URL` contra un stack levantado y modo autónomo con `dataDir` temporal y `fake-provider/server.mjs`.
   - Separar la instalación (`make setup-e2e`: `npm ci && npx playwright install chromium`) de la ejecución (`make e2e`: solo `npx playwright test`), evitando descargas de red en cada corrida.
5. **Optimización de caché Docker (recomendada en P2):**
   - En `backend/Dockerfile`, copiar solo `pyproject.toml` (o separar dependencias del paquete editable) antes de `COPY app ./app` para que editar código en `backend/app/` no invalide la capa de `pip install`.

### 3.4. Workflows de GitHub Actions (`.github/workflows/`)

Se añade un workflow principal `.github/workflows/ci.yml` con disparadores `push`, `pull_request` y `workflow_dispatch`:

- **Detección de cambios por ruta (`dorny/paths-filter` o `git diff`)** en `push`/`pull_request` para ejecutar solo los jobs afectados:
  - `docs-context`: corre siempre que cambien `.agents/**` o `*.md` (`build_context_index.py --check` + `check_implications.py`).
  - `backend`: corre si cambia `backend/**` o `scripts/**` (invoca `scripts/verify_ci.py --pipeline backend --mode local`).
  - `frontend`: corre si cambia `frontend/**` (invoca `scripts/verify_ci.py --pipeline frontend --mode local`).
  - `docker-smoke-e2e`: corre si cambian `backend/**`, `frontend/**`, `e2e/**`, `Dockerfile*`, `docker-compose*.yml` o `scripts/smoke.sh` (usa `docker/setup-buildx-action` con caché `type=gha`, ejecuta `scripts/verify-stack.sh --isolated`, luego Playwright E2E contra el stack sano o en modo autónomo con `fake-provider`, y sube `.ci-logs/` + `playwright-report/` como artifacts solo en fallo).
- **Soporte `workflow_dispatch`:** acepta `pipeline` (`docs`, `fast`, `backend`, `frontend`, `fullstack-docker`) y opcionalmente `targets` para que el skill pueda disparar exactamente el pipeline declarado por un spec sobre una rama pusheada.
- **Job Summary compacto:** cada job escribe el JSON/tabla resumida en `$GITHUB_STEP_SUMMARY`, permitiendo que el agente o el usuario vea el resultado en segundos sin abrir logs crudos.

### 3.5. Reconciliación de `Makefile`

`Makefile` delega sus targets de calidad a `scripts/verify_ci.py` / `scripts/ci.sh` para eliminar deriva:
- `make lint` → `Tier 1 (fast)` (incluye `ruff format --check .`).
- `make test` / `make coverage` → `Tier 2` (unifica `npm run test:coverage` y ubicación temporal de `coverage.json`).
- `make check-data` y `make check-context` → incluidos en `Tier 0 (docs)` (estricto por defecto).
- `make setup` → añade `setup-e2e` o target separado `make setup-e2e` para aprovisionar Playwright una sola vez.
- `make smoke` → delega en `scripts/verify-stack.sh --isolated`.
- `make ci` → delega en `scripts/verify_ci.py --pipeline fullstack-docker --mode local`.

---

## 4. Diseño del nuevo skill: `ci-pipeline-verification`

**Ubicación propuesta:** `.agents/skills/ci-pipeline-verification/SKILL.md`.

### 4.1. Propósito y reglas de activación

- **Cuándo usarlo:**
  - Al terminar la implementación de un spec o cambio de código/configuración, para ejecutar el gate de verificación declarado.
  - Antes de archivar un spec (`archive-spec`, Paso 1).
- **Cuándo NO usarlo:**
  - Consultas de solo lectura, exploración o redacción inicial de planes/specs (excepto `docs` / `build_context_index.py --check` vía `project-context`).
  - Cuando otro coordinador o agente ya posee la verificación de la tarea (regla de dueño único).

### 4.2. Matriz de selección de pipeline

1. **Fuente primaria:** leer el frontmatter YAML del spec activo (`ci_pipelines`, `ci_test_targets`, `requires_docker_smoke`).
2. **Fallback (si no hay spec o el spec es antiguo):** inferir el pipeline a partir de `git status` / archivos modificados:
   - Solo `.agents/**` o `*.md` → `docs`
   - Solo `backend/**` → `backend`
   - Solo `frontend/**` → `frontend`
   - Ambos, `Dockerfile*`, `docker-compose*.yml`, `e2e/**` o `scripts/smoke.sh` → `fullstack-docker`

### 4.3. Estrategia de ejecución (`mode: auto | remote | local`)

- **`remote` (preferido cuando los cambios están en una rama pusheada o cuando el sandbox no tiene Docker):**
  - Usa `gh` CLI encapsulado dentro de `scripts/verify_ci.py --mode remote`:
    - Si ya existe un run activo/completado para el `HEAD` SHA, se adjunta a él; si no, dispara `gh workflow run ci.yml -f pipeline=<name>`.
    - Espera la finalización en **un solo comando acotado** (`gh run watch --exit-status` / espera reactiva en background, nunca polling en bucle por turnos).
    - Descarga/imprime únicamente el resumen compacto (`status`, `run_id`, URL, jobs y, solo en fallo, extracto de `gh run view --log-failed` truncado a ~40 líneas).
- **`local` (cambios sin push o trabajo 100% offline):**
  - Invoca `scripts/verify_ci.py --pipeline <name> --mode local --format text`.
  - Si el pipeline requiere Docker y el entorno actual no expone `docker` (código de salida `2`), reporta el bloqueo explícitamente y sugiere ejecutar `--mode remote` tras hacer push o correr fuera de sandbox según permisos.
- **`auto` (default):** usa `remote` si `HEAD` coincide con la rama remota y `gh` está autenticado (especialmente para `fullstack-docker`); en caso contrario usa `local`.

### 4.4. Reglas anti-consumo de tokens del skill

1. **Prohibido ejecutar suites completas manualmente** (`pytest`, `vitest`, `docker compose up --build`, `docker compose logs`) como sustituto del pipeline cuando el skill aplica.
2. **Lectura perezosa de fallos:** consumir primero el digest compacto de salida. Solo abrir `.ci-logs/<run-id>/<step>.log` (con rango acotado `StartLine`/`EndLine` alrededor del error) si el extracto no basta para diagnosticar la causa raíz.
3. **Máximo 1 invocación por ronda de corrección:** corregir todos los fallos reportados por `--keep-going` antes de relanzar el pipeline.
4. **Compatibilidad con `subagent-two-turn-limit`:** si el coordinador delega la verificación a un subagente, este consume 1 tool call en `scripts/verify_ci.py ...` y reporta el digest en su respuesta final.

---

## 5. Integración y cambios en skills existentes

| Skill existente | Cambio propuesto |
| --- | --- |
| **`create-project-spec`** (`.agents/skills/create-project-spec/SKILL.md`) | 1. Exigir frontmatter YAML declarativo (`status`, `scope`, `ci_pipelines`, `ci_test_targets`, `requires_docker_smoke`).<br>2. Dividir la sección de verificación en dos subsecciones: **Criterios de aceptación conductuales** (solo resultados observables, sin comandos imperativos) y **Contrato de verificación automatizada** (tabla Criterio → Pipeline/Job → `automated \| manual_only`).<br>3. Definir el **formato de evidencia compacto** (`run_id` o `ref`, modo, fecha, `status`, conteos), prohibiendo pegar logs crudos en specs o bitácoras.<br>4. Prohibir instrucciones ad-hoc de `docker compose logs` o loops de test manuales cuando exista un pipeline que lo cubra. |
| **`docker-rebuild-after-changes`** (`.agents/skills/docker-rebuild-after-changes/SKILL.md`) | Evolucionar a **shim delgado** que delega toda la mecánica a `scripts/verify-stack.sh --rebuild`. Se reserva estrictamente para actualizar el stack Docker local vivo del usuario cuando sea requerido al final de la tarea; toda verificación de build/smoke/E2E de specs pasa a `ci-pipeline-verification`. Se mantienen sus políticas de dueño único y omisión en cambios solo-docs. |
| **`project-context`** (`.agents/skills/project-context/SKILL.md`) | Sin cambios de responsabilidad: sigue siendo dueño del rebuild y check final de `.agents/context/context.db` tras cambios locales. CI ejecuta `--check` en modo solo lectura para detectar índices desactualizados en PRs. |
| **`archive-spec`** (`.agents/skills/archive-spec/SKILL.md`) | En el Paso 1 (*Confirm implementation, tests/checks, and deploy are complete*), aceptar explícitamente la referencia compacta de un run exitoso de `ci-pipeline-verification` (`run_id`/URL/SHA y fecha) como prueba de verificación, evitando re-ejecutar tests al archivar. |
| **`subagent-two-turn-limit`** | Sin cambios; `ci-pipeline-verification` se diseña para operar en 1 tool call por ejecución. |

---

## 6. Plan de implementación sugerido

### Fase P0 — Base determinista local y salida compacta
1. Crear `scripts/verify_ci.py` (runner parametrizado por tier, `--keep-going`/`--fail-fast`, códigos de salida `0`/`1`/`2`, captura de logs en `.ci-logs/` y salida compacta JSON/texto).
2. Reconciliar `Makefile` y `scripts/ci.sh` para delegar en `scripts/verify_ci.py`, corrigiendo las derivas (`ruff format --check`, `check-data`, `test:coverage`, `coverage.json` fuera de `backend/`, separación de `make setup-e2e` vs `make e2e` offline).
3. Añadir `.ci-logs/` a `.gitignore`.

### Fase P1 — Aislamiento Docker y smoke fortalecido
4. Crear `docker-compose.ci.yml` (volumen efímero, neutralización de `.env`) y `scripts/verify-stack.sh` (`--isolated` y `--rebuild` con lockfile, manejo seguro de `:8000` y `./data`, salida compacta y teardown `EXIT`).
5. Fortalecer `scripts/smoke.sh` (comprobación de `scan_id` exacto tras restart, verificación HTTP 200 de `FRONTEND_PORT`, chequeo de fugas de claves desde el contenedor).
6. Optimizar caché de capas en `backend/Dockerfile` (separar instalación de dependencias de `COPY app`) si no altera el runtime.

### Fase P2 — Workflows de GitHub Actions y modo remoto
7. Crear `.github/workflows/ci.yml` con path filters, `workflow_dispatch`, caché Buildx (`type=gha`), resumen en `$GITHUB_STEP_SUMMARY` y artifacts solo en fallo.
8. Implementar `--mode remote` y `--mode auto` en `scripts/verify_ci.py` usando `gh` CLI (`workflow run` / `run watch` / `run view --log-failed` truncado).

### Fase P3 — Skills y plantilla de specs
9. Crear `.agents/skills/ci-pipeline-verification/SKILL.md`.
10. Actualizar `.agents/skills/create-project-spec/SKILL.md`, `.agents/skills/docker-rebuild-after-changes/SKILL.md`, `.agents/skills/archive-spec/SKILL.md` y `.agents/README.md`.
11. Migrar [logging-observability-spec.md](../history/specs/logging-observability-spec.md) (opcional, como ejemplo piloto) para incluir frontmatter declarativo y tabla de contrato CI.

---

## 7. Criterios de aceptación y verificación

### 7.1. Criterios de aceptación conductuales
1. Un agente puede verificar cambios de `docs`, `backend`, `frontend` o `fullstack-docker` con **un solo comando** y recibir un resumen compacto (≤ ~2 KB) sin volcar logs completos al contexto.
2. En un fallo intencional de lint, test o smoke, el resumen identifica exactamente el paso y el caso fallido con extracto acotado y ruta/URL al log completo, devolviendo código de salida `1`.
3. Ante un prerequisito ausente (p. ej. sin Docker o sin Chromium), el runner devuelve código de salida `2` con diagnóstico accionable sin confundirlo con fallo de código.
4. La ejecución `fullstack-docker` / `smoke` en modo `--isolated` no modifica `./data/jobscan.db`, no colisiona con un servidor local en `:8000`, valida persistencia por `scan_id` exacto y frontend HTTP 200, y limpia sus contenedores/volúmenes al terminar (incluso en fallo).
5. `make lint`, `make coverage`, `make e2e` y `scripts/ci.sh` comparten una única definición de comandos sin deriva y operan offline tras `make setup` / `make setup-e2e`.
6. El workflow `.github/workflows/ci.yml` ejecuta las mismas verificaciones en PRs/pushes y admite `workflow_dispatch` consumible desde `scripts/verify_ci.py --mode remote`.
7. Los nuevos specs creados con `create-project-spec` declaran sus pipelines CI en frontmatter y delegan verificación a `ci-pipeline-verification`.

### 7.2. Contrato de verificación automatizada

| Criterio | Pipeline | Job / Objetivo | Tipo |
| --- | --- | --- | --- |
| Paridad `docs` e índice de contexto | `docs` | `check_implications.py` + `build_context_index.py --check` | `automated` |
| Códigos de salida `0`/`1`/`2` y salida ≤ 2 KB del runner | `backend` | Tests unitarios del runner (`tests/test_verify_ci.py` o equivalente en `scripts/`) | `automated` |
| Lint, tipos, tests y cobertura sin deriva | `backend`, `frontend` | Jobs `backend` y `frontend` en `ci.yml` | `automated` |
| Aislamiento Docker, `scan_id`, frontend 200 y teardown | `fullstack-docker` | `scripts/verify-stack.sh --isolated` + `e2e` en `ci.yml` | `automated` |
| Disparador `workflow_dispatch` y lectura vía `gh` | `fullstack-docker` | Corrida piloto en rama de PR en GitHub Actions | `automated` |
| Refresco del stack Docker local vivo (`--rebuild`) con puerto `:8000` ocupado | N/A | Prueba puntual en host con Docker Desktop | `manual_only` |

**Formato de evidencia esperado al implementar:** registrar `ref` (SHA / `run_id` / URL), `mode` (`remote`/`local`), fecha y tabla resumida de pasos; no adjuntar logs crudos.

---

## 8. Fuera de alcance

- Despliegue continuo a servidores remotos o nube (ResuMatch es una aplicación estrictamente local y offline-first).
- Ejecución de llamadas a proveedores LLM reales en CI (solo pruebas deterministas y `fake-provider` local en E2E).
- Instalación obligatoria de `act` en máquinas locales (el modo local usa directamente los scripts del repositorio y Docker Compose cuando aplica).
- Cambios en contratos de dominio (`01-contracts-core.md`, `02-contracts-llm.md`, `03-contracts-rewrite.md`) o decisiones 16–19.
