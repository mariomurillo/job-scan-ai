---
status: archived
archived_at: 2026-12-27
created: 2026-12-27
scope: backend
ci_pipelines:
  - backend
  - docs
ci_test_targets:
  - backend/tests/test_logging.py
requires_docker_smoke: false
---

# Spec de seguimiento: logging y observabilidad

**Estado:** finalizada y archivada por decisión del usuario (2026-12-27). Origen: [spec de logging finalizada y archivada](logging-observability-spec.md). Pendientes de auditoría trasladados a la [nueva spec de seguimiento](../../specs/logging-privacy-audit-remaining-spec.md). El usuario dio por finalizada esa entrega y solicitó registrar por separado lo que falta; el cierre no afirma que cada criterio anterior se haya cumplido.

## Contexto y alcance

Ya existen logging por niveles, correlación mediante IDs efímeros, eventos de scan, rewrite y llamadas IA, y un runbook de operación. En la entrega anterior se ejecutaron 284 pruebas enfocadas; una suite ampliada tuvo 1.596 pruebas aprobadas, tres fallos por expectativas antiguas y tres casos esperados como fallidos; los tres fallos se corrigieron y pasaron individualmente. Docker se reconstruyó y se verificaron backend y frontend. No se repitió la suite ampliada completa tras ajustar las pruebas.

Completar y verificar las partes aún abiertas sin cambiar el consentimiento, resultados de análisis ni garantías de privacidad. Confirmar el estado en código y pruebas antes de implementar: las observaciones siguientes indican trabajo identificado, no una auditoría exhaustiva ni una afirmación de que cada mecanismo falte por completo.

## Pendientes

1. **Esquema y cobertura**: definir y aplicar un contrato uniforme de eventos y campos permitidos, con hora UTC, operación, etapa, resultado, duración y correlación cuando correspondan. Normalizar valores no reconocidos y revisar coherencia de niveles y resultados HTTP, evitando duplicados. Mantener la salida local y INFO por defecto.
2. **Diagnóstico IA**: revisar el límite HTTP común y todos los flujos de scan, rewrite, sugerencias, prueba de proveedor y catálogo. Completar, donde falte, clasificación segura de fallos, duración, estado y razón de fallback, así como `finish_reason` normalizado cuando esté disponible; asegurar que una sola capa registre cada fallo operativo. No registrar prompts, respuestas, excepciones libres, modelos personalizados ni URLs.
3. **Privacidad integral**: auditar eventos existentes y emisiones de dependencias, access logs y errores. En INFO y DEBUG probar marcadores únicos para CV, vacantes, hechos, ubicación, nombre de archivo, búsqueda, URLs, credenciales, mensajes de excepciones y respuestas IA en éxito y fallos. La redacción por patrones no sustituye la lista permitida. Verificar que ningún contenido sensible ni ID persistente termine en logs.
4. **Comprobaciones de comportamiento**: probar proveedor desactivado, consentimiento faltante, timeout, error HTTP, respuesta inválida, fallo de caché, éxito y fallback determinista; probar aislamiento concurrente de correlación, rutas parametrizadas, salud silenciosa, niveles inválidos, 5xx y ausencia de eventos duplicados. Confirmar que rewrite sigue fail-closed y no cambia el contrato de la API.
5. **Runbook y operación**: revisar el runbook contra los eventos realmente emitidos y documentar cómo se gestiona la retención de logs en Docker en el host. Evaluar frontend solo si existe una necesidad de diagnóstico no cubierta por backend; no incorporar telemetría. Delegar toda la verificación automatizada de suites y lint a `ci-pipeline-verification`.

## Criterios de aceptación y verificación

### Criterios de aceptación conductuales

- Los eventos instrumentados cumplen el esquema y niveles definidos; no muestran contenido sensible ni IDs persistentes en pruebas a INFO y DEBUG.
- Los fallos de IA y sus fallbacks son identificables y categorizados de forma segura; scan y rewrite conservan sus resultados y garantías existentes.
- Las pruebas de logging, privacidad, concurrencia y regresión del backend pasan en CI sin presentar trabajo no verificado como terminado.
- El runbook refleja la implementación real y documenta el manejo de retención en host.

### Contrato de verificación automatizada

Delegar la ejecución al skill `ci-pipeline-verification` (`python3 scripts/verify_ci.py --from-spec .agents/history/specs/logging-observability-follow-up-spec.md --mode auto`) en lugar de lanzar suites o loops Docker manualmente:

| Criterio | Pipeline | Job / Objetivo | Tipo |
| --- | --- | --- | --- |
| Esquema, privacidad INFO/DEBUG, concurrencia y fallos IA | `backend` | `CI/Backend` (`backend/tests/test_logging.py` + suite completa y cobertura) | `automated` |
| Consistencia de runbook, specs e índice de contexto | `docs` | `CI/Docs & Context Index` (`build_context_index.py --check`) | `automated` |
| Salud de contenedores y stdout en Docker (si cambian runtime/Docker) | `docker-smoke` | `CI/Docker Smoke` (`scripts/verify-stack.sh --isolated`) | `automated` |
| Retención de logs de Docker gestionada en el host / refresco stack local vivo | N/A | Revisión de runbook + `docker-rebuild-after-changes` (`scripts/verify-stack.sh --rebuild`) si aplica | `manual_only` |

**Formato de evidencia esperado al implementar:** registrar `ref` (SHA / CI `run_id` / URL), `mode` (`remote`/`local`), fecha y resumen compacto de pasos; no adjuntar logs crudos.

## Fuera de alcance

Cambiar modelos, prompts o algoritmos de negocio, habilitar telemetría, imponer retención en el host o agregar servicios externos.

## Evidencia de cierre

GitHub Actions, modo remoto, commit `9cb2cec`, ejecución [52204164270](https://github.com/mariomurillo/job-scan-ai/actions/runs/52204164270), 2026-12-28 UTC: backend con cobertura, documentación, Docker Smoke, ambos shards E2E y CI Gate aprobados; frontend omitido por filtro de rutas. El cierre no afirma que se haya completado la auditoría integral pendiente.
