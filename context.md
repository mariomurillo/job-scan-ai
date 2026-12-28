# Contexto del proyecto — ResuMatch (job-scan-ai)

Última actualización: 2026-12-27.

Aplicación local y offline-first para analizar CVs frente a descripciones de oferta (JD) y generar reescrituras deterministas auditables. Solo uso local; sin telemetría ni copia de activos o marca de Jobscan.

## Stack y puertos
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 en `127.0.0.1:8000` (`GET /api/v1/health`, `engine_version: 1.1.0`).
- **Frontend**: React 18, Vite 5, TypeScript 5, TanStack Query 5 en `localhost:5173`.
- **Persistencia**: SQLite `./data/jobscan.db` + ficheros en `./data/uploads/`.
- **E2E**: Playwright (`e2e/tests/`).

## Comandos `make` clave
- Entorno: `make setup`, `make dev`, `make docker-up`, `make docker-down`.
- Calidad: `make test`, `make lint`, `make coverage`, `make e2e`, `make ci`, `make check-context`.
- LLM y datos: `make configure-llm`, `make backup`, `make restore`, `make reset-data`.

## Mapa del repositorio
Consulta `.agents/context/context.db` (FTS5) para buscar archivos, rutas o símbolos exactos.
```text
backend/app/{api,services,llm,rewrite,nlp,scoring,checks,parsing,db}/
frontend/src/{pages,features,api}/ y frontend/src/strings.ts
e2e/tests/         # pruebas Playwright contra stack en ejecución
scripts/           # utilidades y constructor del índice context.db
.agents/           # contexto L0/L1/L2, docs, decisiones, runbooks, planes, skills
```

## Invariantes principales
- **Scan pipeline**: síncrono y determinista (<2s en CPU local); goldens congelados salvo decisión explícita.
- **LLM opcional**: desactivado por defecto. Resolución de ajustes: `env > DB > default`. Claves solo por variables de entorno. Exige doble consentimiento (`consent` y `resume_consent`). Presupuesto: 20s remoto / 8s local.
- **Rewrite**: 100% determinista, *fail-closed*, sin invención. Los hechos confirmados por el usuario (*user facts*) y la ubicación nunca se envían al LLM ni a logs. El plan 19 promueve empleos mal ubicados solo dentro de rewrite.

## Punteros L0/L1/L2
- Hub de agentes: [.agents/README.md](.agents/README.md)
- Decisiones cerradas (16–19): [.agents/decisions/INDEX.md](.agents/decisions/INDEX.md)
- Contratos y arquitectura: [.agents/docs/specs/00-overview.md](.agents/docs/specs/00-overview.md), [01-core](.agents/docs/specs/01-contracts-core.md), [02-llm](.agents/docs/specs/02-contracts-llm.md), [03-rewrite](.agents/docs/specs/03-contracts-rewrite.md)
- Índice SQLite FTS5: [.agents/context/README.md](.agents/context/README.md)
- Runbook LLM: [.agents/runbooks/llm-debug.md](.agents/runbooks/llm-debug.md)

## Trampas operativas
- **Puerto 8000 ocupado**: ejecutar `pkill -f uvicorn` antes de `make docker-up` si queda un backend local activo.
- **Permisos de `./data`**: el contenedor corre con `uid 1000`; asegurar propiedad correcta si se crea `./data` desde host.
- **E2E**: requiere stack levantado y `E2E_BASE_URL` apuntando a la instancia objetivo.
- **Goldens**: actualizar solo cuando una decisión aceptada lo autorice: `pytest tests/golden --update-golden`.
- **Endpoints de rewrite**: `POST /api/v1/scans/{id}/rewrite`, `POST /api/v1/rewrites/{rid}/facts` (no existe `PATCH` para facts).
- **`.env`**: sin saltos de línea incrustados en claves API; los cambios de proveedor/modelo/host revocan el consentimiento LLM.
