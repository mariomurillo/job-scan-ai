---
status: archived
archived_at: 2026-12-28
replaced_by: .agents/specs/logging-privacy-audit-remaining-spec.md
created: 2026-12-27
scope: backend
ci_pipelines:
  - backend
  - docs
ci_test_targets:
  - backend/tests/test_logging.py
requires_docker_smoke: false
---

# Spec: auditoría de privacidad y cobertura de logging

Estado: archivada por decisión del usuario. Los criterios no cubiertos continúan en la [spec de seguimiento](../../specs/logging-privacy-audit-remaining-spec.md); este cierre no implica auditoría integral completada. Continúa los puntos aún no verificados de la [spec de seguimiento archivada](logging-observability-follow-up-spec.md); el usuario aprobó cerrar esa entrega sin afirmar que la auditoría integral esté completa.

## Objetivo y alcance

Confirmar que el logging de backend y flujos de IA aplica de manera uniforme el contrato de privacidad y eventos en éxito y fallo. La entrega anterior implementó timestamps UTC, correlación por solicitud, categorías seguras, eventos de fallback y pruebas específicas. CI remoto aprobó en el commit `9cb2cec` (ejecución [52204164270](https://github.com/mariomurillo/job-scan-ai/actions/runs/52204164270), 2026-12-28 UTC); esa evidencia no sustituye la auditoría descrita aquí.

## Trabajo pendiente

1. Auditar todos los eventos de proveedores, scan, rewrite, sugerencias, configuración y catálogo, así como access logs, dependencias y excepciones, para identificar campos no normalizados, eventos duplicados o categorías de fallos incompletas. Corregir lo encontrado sin alterar resultados, consentimientos ni comportamiento fail-closed.
2. Verificar con marcadores únicos en INFO y DEBUG, tanto en éxito como en fallos pertinentes, CV, vacante, hechos, ubicación, nombres de archivo, búsqueda, URL, credenciales, mensajes de excepción y respuestas IA. Cubrir rutas reales de cada categoría, no solo cadenas sintéticas en una entrada distinta. Confirmar que no aparecen IDs persistentes ni contenido sensible en ninguna salida de logging controlada por la aplicación.
3. Comprobar sistemáticamente escenarios de proveedor desactivado, consentimiento faltante, timeout, HTTP de error, respuesta inválida, fallo de caché y fallback determinista. Documentar limitaciones reales de dependencias y cualquier cobertura que no pueda verificarse.
4. Revisar el runbook contra los eventos finales. No agregar telemetría, cambiar retención del host ni modificar modelos, prompts o algoritmos.

## Criterios de aceptación

- La auditoría identifica los emisores y confirma, con pruebas representativas de las rutas reales, que los datos prohibidos no se registran en INFO ni DEBUG.
- Los fallos de IA y fallbacks son identificables mediante categorías cerradas sin duplicaciones operativas; scan y rewrite conservan sus contratos.
- Los resultados y limitaciones se registran con referencia exacta de GitHub Actions; no se presenta cobertura no probada como completa.

## Verificación

| Criterio | Pipeline | Job / objetivo | Tipo |
| --- | --- | --- | --- |
| Privacidad, fallbacks, eventos y regresiones | `backend` | `CI/Backend`, pruebas de logging y suite completa | `automated` |
| Índice, documentos y runbook | `docs` | `CI/Docs & Context Index` | `automated` |
| Runtime de contenedores si cambia backend | `docker-smoke` | `CI/Docker Smoke` | `automated` |
| Retención en host y refresco local cuando aplique | N/A | Inspección del runbook y skill de Docker | `manual_only` |

Usar `ci-pipeline-verification` con GitHub Actions; registrar SHA, modo, fecha y resumen de jobs sin logs crudos.

## Resultado de esta entrega

Se añadieron eventos para el fallback de categorización inválida, pruebas de privacidad en rutas seleccionadas y aclaraciones del runbook. GitHub Actions remoto aprobó Backend, Docs & Context Index, Docker Smoke, ambos E2E y CI Gate en el SHA `fc1b593`, [ejecución 52272415687](https://github.com/mariomurillo/job-scan-ai/actions/runs/52272415687), 2026-12-28 UTC. La matriz incompleta y sus verificaciones continúan en la spec de seguimiento.
