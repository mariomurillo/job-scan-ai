---
status: proposed
created: 2026-12-28
scope: backend
ci_pipelines:
  - backend
  - docs
ci_test_targets:
  - backend/tests/test_logging.py
requires_docker_smoke: false
---

# Spec: completar la auditoría de privacidad de logging

Continúa la [auditoría archivada](../history/specs/logging-privacy-audit-spec.md). El cierre anterior documenta pruebas representativas, no una auditoría integral.

## Pendientes

1. Completar la matriz de pruebas en rutas reales y en INFO y DEBUG, para éxito y fallos, de rewrite, sugerencias, configuración, catálogo, proveedores, scan y fallback determinista. Usar marcadores distintos para CV, vacante, hechos, ubicación, nombres de archivo, búsqueda, URL, credenciales, excepciones, respuestas IA e IDs persistentes, según corresponda a cada ruta.
2. Verificar proveedor desactivado, consentimiento faltante, timeout, error HTTP, respuesta inválida, errores de lectura y escritura de caché y fallback determinista. Comprobar categorías cerradas, ausencia de eventos operativos duplicados y preservación de resultados, consentimiento y fail-closed.
3. Auditar access logs, excepciones, handlers externos y dependencias, documentando explícitamente cualquier límite no verificable. Revisar el runbook frente a los eventos finales. No añadir telemetría ni cambiar modelos, prompts, algoritmos o retención del host.
4. Registrar resultados y limitaciones con SHA y enlace exacto a GitHub Actions; no declarar cobertura no probada como completa.

## Verificación

Usar `ci-pipeline-verification` con GitHub Actions: Backend y Docs & Context Index; incluir Docker Smoke si cambia backend. Inspeccionar manualmente las limitaciones de retención del host. Mantener el spec abierto hasta cubrir o transferir explícitamente los pendientes.
