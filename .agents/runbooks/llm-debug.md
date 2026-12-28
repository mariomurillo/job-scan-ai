---
status: accepted
updated: 2026-12-27
scope: llm-runbook
---

# Runbook — Depuración LLM

Guía rápida para diagnosticar fallos en la extracción de skills opcional con LLM.

## 1. Salto de línea `\n` incrustado en la clave API (`.env`)
- **Síntoma**: `ValueError: Invalid header value` al lanzar peticiones HTTP.
- **Diagnóstico**: `grep KEY .env | cat -A` (buscar `\r`, `$` o espacios al final).
- **Solución**: limpiar la variable de entorno y reiniciar el contenedor.

## 2. Modelo inexistente en OpenRouter
- **Síntoma**: HTTP 400 en escaneo real aunque la prueba de Ajustes pase (la prueba usa una JD corta y puede enmascarar incompatibilidades).
- **Diagnóstico**: verificar disponibilidad real con `GET https://openrouter.ai/api/v1/models`.
- **Solución**: configurar un ID de modelo exacto y vigente.

## 3. Modelos de razonamiento agotan el presupuesto de tokens
- **Síntoma**: `invalid_response` con `finish_reason: length` y `content: null` porque `reasoning_tokens` consume el límite (p. ej. `mistral-5-flash`).
- **Mitigación**: usar prompt directo, `MAX_OUTPUT_TOKENS=8192` y enviar `max_completion_tokens`.

## 4. Revocación de consentimiento al cambiar configuración
- **Síntoma**: mensaje `"AI skill extraction is selected but not fully set up"`.
- **Causa**: cambiar proveedor, modelo o host revoca automáticamente ambos consentimientos (`consent` y `resume_consent`).
- **Solución**: volver a aceptar ambos consentimientos en Ajustes tras guardar cambios.

## 5. Logs de diagnóstico

Consultar `docker compose logs --tail=200 backend`. Cada evento HTTP de aplicación incluye `request_id`, también presente en `X-Request-ID`; buscar ese valor para correlacionar los eventos de aplicación de la misma petición. Los logs de dependencias no garantizan esta correlación. Se registran plantillas de ruta y no valores de parámetros o búsquedas. Los health checks exitosos no generan eventos de petición.

- `resumatch.scan`: `scan_llm` indica etapa, resultado, categoría y fallback; `scan_completed` resume el escaneo.
- `resumatch.llm.usage`: `llm_usage` indica contadores agregados de tokens y caché; `llm_request` muestra duración en DEBUG.
- `resumatch.llm.settings`: `provider_test` y `model_catalog` indican el resultado de prueba y catálogo.
- `resumatch.rewrite` y `resumatch.rewrite.suggestions`: resultado de rewrite, verificaciones y sugerencias sin contenido del usuario.

INFO es el nivel predeterminado. Para investigar, configurar `RESUMATCH_LOG_LEVEL=DEBUG` en el entorno del backend y recrear o reiniciar el servicio para que tome el cambio; volver a INFO después. DEBUG no habilita registro de prompts, respuestas, CV, hechos, claves, URLs ni trazas de excepciones. Los niveles admitidos son DEBUG, INFO, WARNING, ERROR y CRITICAL; un valor inválido usa INFO.

Las excepciones inesperadas se registran sin su mensaje ni traceback; el evento HTTP solo indica el fallo general. El access log de Uvicorn está deshabilitado y los loggers de httpx, httpcore y urllib3 se limitan a WARNING, pero el contenido de otras dependencias o handlers externos no está garantizado.

La aplicación emite logs al flujo estándar del contenedor y no configura archivos propios; la retención y rotación dependen del driver y de la configuración Docker del host. No se envía telemetría.
