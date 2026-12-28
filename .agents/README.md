# `.agents/` — Hub de contexto y especificaciones de ResuMatch

Punto de entrada para agentes de ingeniería. Mantiene contexto por capas (L0–L2), decisiones cerradas, contratos, índice FTS5, runbooks y planes.

## Mapa de capas
| Capa | Ruta | Propósito |
| --- | --- | --- |
| L0 | [../context.md](../context.md) | Guía permanente del repo, comandos, invariantes y trampas. |
| L1 | [decisions/INDEX.md](decisions/INDEX.md) | Decisiones cerradas activas (16–19); mandan sobre planes archivados. |
| L1/L2 | [docs/specs/00-overview.md](docs/specs/00-overview.md) | Visión general y arquitectura del sistema. |
| L2 | [docs/specs/01-contracts-core.md](docs/specs/01-contracts-core.md), [02-llm](docs/specs/02-contracts-llm.md), [03-rewrite](docs/specs/03-contracts-rewrite.md) | Contratos vigentes (core, LLM, rewrite). |
| Specs | `specs/` | Propuestas de specs de features y bitácoras activas. |
| L1 | [context/README.md](context/README.md) | Uso del índice SQLite FTS5 ([context/context.db](context/context.db)). |
| L2 | [runbooks/llm-debug.md](runbooks/llm-debug.md) | Diagnóstico de problemas frecuentes con LLM. |
| Docs | `docs/` | Guías de usuario y referencia (LLM, CV, implicaciones, calibración). |
| Planes | `plans/active/` y [plans/archive/INDEX.md](plans/archive/INDEX.md) | Planes activos e históricos cerrados. |
| Histórico | [history/INDEX.md](history/INDEX.md) | Specs, bitácoras e investigación archivada. |
| Skills | `skills/` | `project-context`, `create-project-spec`, `archive-spec`, `ci-pipeline-verification`, `docker-rebuild-after-changes`, `subagent-two-turn-limit`. |

## Reglas permanentes para agentes
1. **Los contratos mandan**: en conflicto entre planes antiguos y specs/decisiones, prevalecen `docs/specs/01–03` y `decisions/`.
2. **Offline por defecto**: sin red ni telemetría salvo llamadas LLM explícitamente configuradas y consentidas por el usuario.
3. **Sin copia de marca**: prohibido copiar texto propietario, estilos o activos de Jobscan.
4. **Idioma y strings**: código, API y UI en inglés; todo texto de interfaz centralizado en `frontend/src/strings.ts`.
5. **Privacidad y secretos**: nunca commitear CVs reales de usuarios, bases `data/` ni claves API.

## Uso de skills

Consulta el catálogo y lee los skills pertinentes antes de usarlos. Estar en el catálogo no implica uso. Al delegar, transmite las reglas aplicables y respeta los permisos.

Coordinación: [agent-efficiency](skills/agent-efficiency/SKILL.md).
