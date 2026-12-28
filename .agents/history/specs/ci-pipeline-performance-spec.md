---
status: archived
created: 2026-12-27
archived_at: 2026-12-27
scope: fullstack
ci_pipelines:
  - docs
  - backend
  - frontend
  - docker-smoke
  - e2e
ci_test_targets: []
requires_docker_smoke: true
---

# Especificación: Optimización de tiempos del pipeline CI en GitHub Actions

**Estado:** archivada (2026-12-27). Fases **P0 + P1 implementadas y verificadas** en PR #1 (`ref=0df973a`, run `52176977323` — 8/8 PASS en 3m17s: `Docker Smoke` 33 s, `Frontend` 47 s, `E2E` 1m57s/1m20s, `Backend` 2m36s). Fase P2 (`pytest-split` 3x) queda como mejora opcional futura no requerida actualmente.

## 1. Problema y línea base observada

Tras habilitar [ci.yml](../../../.github/workflows/ci.yml) en el PR #1 (con `dorny/paths-filter`, `pytest -n auto` y Buildx `type=gha`), los tiempos medidos en `ubuntu-latest` son:

| Job | Tiempo base actual | Cuello de botella principal | Meta propuesta |
| --- | --- | --- | --- |
| `CI/Detect Changes` | ~6 s | N/A | ~6 s |
| `CI/Docs & Context Index` | ~8 s | N/A | ~8 s |
| `CI/Frontend` | ~1m03s | `vitest run --coverage` + pasos secuenciales | ~35–45 s |
| `CI/Docker Smoke` | ~2m52s (caché fría) | `COPY app ./app` antes de `pip install` en `backend/Dockerfile` invalida la capa de dependencias en cada cambio de código | ~30–45 s |
| `CI/E2E` | ~4m07s | `workers: 1` secuencial (44 tests ≈ 2m30s) + setup `pip`/`npm`/Playwright (~1m30s) | ~1m45s–2m00s |
| `CI/Backend` | ~4m54s | 2,211 tests (Hypothesis + corpus PDF/DOCX/ReportLab) + overhead de `coverage.py` + instalación con `pip` | ~1m15s–1m45s |

**Objetivo:** reducir el tiempo total de reloj (*wall-clock*) del pipeline completo por debajo de **~2 minutos** en PRs y acelerar también las corridas completas en `main`, manteniendo intactos los umbrales de cobertura (`global >= 85%`, `scoring/checks/nlp >= 90%`), la ejecución completa en merges a `main` y la paridad local.

---

## 2. Principios y restricciones

- **Merges a `main` siempre completos:** `push` a `main` sigue ejecutando todos los jobs y la batería completa de pruebas (incluyendo `max_examples` completo de Hypothesis y cobertura).
- **Sin debilitar garantías de calidad:** no se eliminan tests ni se bajan umbrales de `scripts/check_backend_coverage.py` ni de Vitest (`lines: 75`).
- **Offline-first local intacto:** las optimizaciones de CI (`uv`, sharding, `COVERAGE_CORE=sysmon`, perfil Hypothesis) no rompen `make test`, `make e2e` ni la ejecución local con `backend/.venv`.
- **Compatibilidad con [ci-cd-verification-pipeline-spec.md](ci-cd-verification-pipeline-spec.md):** esta especificación complementa el flujo de verificación CI/CD optimizando la duración de los jobs en `.github/workflows/ci.yml`.

---

## 3. Optimizaciones propuestas por capa

### 3.1. Backend (`CI/Backend`: ~4m54s → ~1m15s–1m45s)

1. **Motor de cobertura nativo de Python 3.12 (`COVERAGE_CORE=sysmon`):**
   - Exportar `COVERAGE_CORE=sysmon` en el paso de `pytest --cov=app` en `.github/workflows/ci.yml` (requiere `coverage >= 7.6`, incluido con `pytest-cov` en Python 3.12). Reduce significativamente el overhead de instrumentación frente a `ctrace`.
2. **Instalación rápida de dependencias con `uv`:**
   - Usar `astral-sh/setup-uv@v5` (con caché de `uv` keyed por `backend/pyproject.toml`) en lugar de `pip install`, reduciendo la instalación de dependencias de ~30–40 s a ~3–5 s tanto en `backend` como en `e2e`.
3. **Perfil de Hypothesis diferenciado (`HYPOTHESIS_PROFILE`):**
   - Registrar en `backend/tests/conftest.py` un perfil `ci_pr` (`max_examples=25`, `deadline=None`) y mantener `default` (`max_examples=100`) para local y `push` a `main`.
   - En `.github/workflows/ci.yml`: exportar `HYPOTHESIS_PROFILE=ci_pr` solo cuando `github.event_name == 'pull_request'`; en `push` a `main` usar `default`.
4. **Sharding en matriz (`pytest-split` en 3 shards):**
   - Dividir `backend` en `strategy.matrix.shard: [1, 2, 3]` usando `pytest-split` (`--splits 3 --group ${{ matrix.shard }}`) junto con `-n auto`.
   - Cada shard genera `.coverage.shard-<n>` y lo sube como artifact efímero (`retention-days: 1`); un job ligero `backend-coverage` (~15 s) ejecuta `coverage combine`, `coverage json -o backend/coverage.json`, `python scripts/check_backend_coverage.py` y `python scripts/check_implications.py`.
   - *Nota:* implementar primero los puntos 1–3 (P0) y medir el tiempo resultante antes de activar el sharding (P2) para confirmar si el sharding sigue siendo necesario.

### 3.2. E2E (`CI/E2E`: ~4m07s → ~1m45s–2m00s)

1. **Sharding nativo de Playwright (`--shard=1/2` y `--shard=2/2`):**
   - Mantener `workers: 1` y `fullyParallel: false` en `e2e/playwright.config.ts` (evita colisiones en el servidor fake LLM y la base temporal).
   - Ejecutar `e2e` como matriz de 2 shards (`--shard=${{ matrix.shard }}/2`), repartiendo los 44 tests en dos runners paralelos (~1m15s de ejecución cada uno).
2. **Setup de `backend/.venv` con `uv`:**
   - Crear `backend/.venv` e instalar `backend[dev]` con `uv venv backend/.venv && uv pip install --python backend/.venv/bin/python -e "backend[dev]"`, ahorrando ~25–30 s por shard.

### 3.3. Docker Smoke (`CI/Docker Smoke`: ~2m52s frío → ~30–45s)

1. **Separar capas de dependencias y código en `backend/Dockerfile`:**
   - Actualmente `backend/Dockerfile` ejecuta `COPY app ./app` antes de `RUN pip install --no-cache-dir ".[pdf]"`, por lo que cualquier edición en `backend/app/` invalida la capa de `pip install`.
   - Reestructurar el stage `builder` para instalar las dependencias declaradas en `pyproject.toml` antes de copiar `app/` (por ejemplo, extrayendo/instalando dependencias primero y luego `pip install --no-deps --no-cache-dir .`), de modo que los cambios de código en `backend/app/` reutilicen 100% la capa de dependencias desde la caché `type=gha`.
2. **Mantener caché Buildx `type=gha` + `SMOKE_NO_BUILD=1`:**
   - Ya implementados en `.github/workflows/ci.yml` y `scripts/smoke.sh`; validar el tiempo en caliente tras la refactorización del Dockerfile.

### 3.4. Frontend (`CI/Frontend`: ~1m03s → ~35–45s)

1. **Cobertura diferenciada PR vs `main` (opcional, P2):**
   - En `pull_request` ejecutar `npm test` (sin instrumentación v8) si se busca rascar ~10–15 s adicionales, manteniendo `npm run test:coverage` obligatorio en `push` a `main` y `workflow_dispatch`.
   - Alternativamente, mantener `npm run test:coverage` siempre si el ahorro resulta menor a 15 s.

---

## 4. Plan de implementación por fases

### Fase P0 — Ganancias rápidas de bajo riesgo (sin sharding)
1. Reestructurar capas de `backend/Dockerfile` para cachear dependencias independientemente de `COPY app ./app`.
2. Añadir `astral-sh/setup-uv@v5` en los jobs `backend` y `e2e` de `.github/workflows/ci.yml`.
3. Exportar `COVERAGE_CORE=sysmon` en `backend` y añadir perfil `HYPOTHESIS_PROFILE=ci_pr` en `backend/tests/conftest.py` (activo solo en `pull_request`).
4. Medir tiempos reales en un PR piloto y compararlos contra la línea base.

### Fase P1 — Sharding paralelo en E2E
5. Configurar matriz `shard: [1, 2]` con `npx playwright test --shard=${{ matrix.shard }}/2` en el job `e2e` de `.github/workflows/ci.yml` y actualizar `ci-gate`.

### Fase P2 — Sharding en Backend (si P0 sigue > 2m30s)
6. Configurar matriz `shard: [1, 2, 3]` con `pytest-split` + job `backend-coverage` (`coverage combine` + `coverage json` + `check_backend_coverage.py`).
7. Evaluar si `CI/Frontend` justifica diferenciar `test` vs `test:coverage` en PRs.

---

## 5. Criterios de aceptación y verificación

### 5.1. Criterios de aceptación conductuales
1. Un cambio en `backend/app/` reconstruye la imagen Docker en `CI/Docker Smoke` reutilizando la capa de dependencias cacheadas (tiempo total de `CI/Docker Smoke` ≤ 60 s con caché caliente).
2. `CI/Backend` en `pull_request` baja por debajo de **2m30s** tras P0 (o **≤ 1m45s** tras P2) manteniendo exactamente los mismos umbrales de `scripts/check_backend_coverage.py`.
3. `CI/E2E` ejecuta los 44 tests repartidos en 2 shards paralelos con **0 fallos** y tiempo de reloj **≤ 2m15s**.
4. En `push` a `main`, corren todos los jobs completos con `HYPOTHESIS_PROFILE=default` y cobertura completa.
5. `backend/Dockerfile` sigue corriendo como `uid 1000` (`app`), mantiene su `HEALTHCHECK` en `:8000/api/v1/health` y pasa `scripts/smoke.sh` sin cambios de comportamiento en runtime.

### 5.2. Contrato de verificación automatizada

| Criterio | Pipeline | Job / Objetivo | Tipo |
| --- | --- | --- | --- |
| Índice de contexto y consistencia de docs | `docs` | `CI/Docs & Context Index` | `automated` |
| Backend lint, tipos, tests, cobertura (`sysmon` + `ci_pr`/`default`) | `backend` | `CI/Backend` (+ `backend-coverage` en P2) | `automated` |
| Frontend lint, tipos, tests y build | `frontend` | `CI/Frontend` | `automated` |
| Caché de capas `backend/Dockerfile`, `uid 1000` y `smoke.sh` | `docker-smoke` | `CI/Docker Smoke` (2 corridas consecutivas: fría y caliente) | `automated` |
| Sharding Playwright 44/44 sin regresiones | `e2e` | `CI/E2E` (`shard 1/2` y `shard 2/2`) | `automated` |

**Formato de evidencia esperado al implementar:** tabla comparativa antes/después con `run_id`, SHA y duración de cada job en GitHub Actions; no pegar logs crudos.

---

## 6. Fuera de alcance

- Caché de resultados de tests basada en hashes de contenido para omitir `pytest`/`vitest` cuando hubo cambios en la misma capa (riesgo de falsos verdes).
- Migración a runners self-hosted o runners pagos de mayor tamaño (`ubuntu-latest-8-cores`).
- Reducción de cobertura mínima o desactivación de tests en `main`.
