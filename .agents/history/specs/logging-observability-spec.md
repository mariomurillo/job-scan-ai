---
status: archived
archived_at: 2026-12-27
---

# Spec: logging y diagnóstico de flujos de IA

Estado: finalizado y archivado por decisión del usuario, 2026-12-27. El alcance implementado y los criterios pendientes se distinguen en la [spec de seguimiento](../../specs/logging-observability-follow-up-spec.md). Este documento se conserva como referencia histórica.

## Problema y situación actual

El proyecto ya tiene logging parcial: `backend/app/logging_config.py` configura formato, redacción y eventos por petición; `config.py` define `RESUMATCH_LOG_LEVEL` (INFO por defecto). Hay eventos en `services/scan_service.py`, `services/rewrite_service.py`, `llm/_common.py` y otros servicios. Sin embargo, los eventos no tienen un contrato común y algunos fallos de IA quedan ocultos por la degradación controlada. Existen trazas con `exc_info=True` cuya redacción por patrones no garantiza la eliminación de contenido arbitrario. El runbook menciona `resumatch.llm.debug`; verificar su correspondencia real al actualizarlo.

Objetivo: poder responder qué operación falló, en qué etapa, con qué categoría, cuánto tardó y si hubo fallback, sin comprometer datos del usuario ni cambiar la funcionalidad. Mantener funcionamiento local, sin telemetría y sin añadir llamadas de red.

## Política de eventos y niveles

- **DEBUG**: pasos internos opcionales y de volumen acotado, como selección de etapa, cache hit/miss y motivo categórico de omisión. Desactivado por defecto; su activación nunca amplía los datos permitidos.
- **INFO**: un evento resumido por operación relevante y sus resultados: inicio/fin solo cuando aporten valor, duración, resultado y, cuando existan, contadores de tokens. Evitar duplicar el evento de request con el de acceso de Uvicorn y excluir health exitoso del registro habitual.
- **WARNING**: fallo recuperable, rechazo de respuesta IA, timeout, configuración inválida, fallo de caché o fallback. Una omisión esperada por proveedor desactivado o falta de consentimiento no es una excepción ni debe inundar el log.
- **ERROR**: fallo inesperado que impide completar la operación o termina en 5xx; emitir una sola señal diagnóstica por fallo. **CRITICAL** queda reservado a imposibilidad de arrancar o continuar el servicio, no a fallos de proveedor individuales.

Usar `logging` existente y salida estándar de contenedor; conservar INFO por defecto y `RESUMATCH_LOG_LEVEL`, validando valores admitidos y comportamiento de valor inválido. Documentar activación temporal de DEBUG y reinicio según el entorno. Eventos de una línea con campos estructurados coherentes (JSON o formato clave=valor escapado) y nombres estables, sin añadir dependencia innecesaria. Campos comunes: timestamp UTC, nivel, logger, `event`, `operation`, `stage`, `outcome`, `duration_ms` y `request_id` cuando aplique. Campos opcionales estrictamente permitidos: proveedor de una lista cerrada, categoría/código de error interno cerrado, estado HTTP numérico, local/remoto, bandera de caché y conteos agregados de tokens o aceptaciones/rechazos. Valores no reconocidos se normalizan a `unknown`; nunca interpolar campos arbitrarios del proveedor.

Generar un `request_id` aleatorio por petición en el servidor y propagarlo mediante contexto seguro para concurrencia a los eventos de la operación, incluidas llamadas síncronas y tareas auxiliares cuando corresponda. Devolverlo en un encabezado de respuesta; no confiar en IDs entrantes sin validación estricta. Usar rutas parametrizadas (`/api/v1/scans/{id}`), no path bruto ni query. No registrar IDs persistentes de scan, rewrite, facts o usuario; revisar y migrar los eventos existentes que los incluyen. Para trabajos fuera de una petición, generar un ID efímero de operación. No usar IDs como etiquetas de métricas.

## Instrumentación propuesta

| Prioridad | Ubicación | Eventos y decisión |
| --- | --- | --- |
| P0 | `backend/app/logging_config.py`, `main.py`, `errors.py` | Configuración común, correlación y resumen HTTP con método, plantilla de ruta, estado y duración. Registrar 5xx inesperado con categoría segura; no serializar excepción ni body. Evitar doble registro en middleware, handler y Uvicorn; no registrar query, IP ni parámetros de ruta. |
| P0 | `services/scan_service.py` (`_extract_llm`, `_call_extractor`) | Registrar resolución, omisión por configuración/consentimiento, hit/miss de caché, intento, resultado y degradación a análisis determinista. WARNING con etapa, código estable y `fallback=deterministic` al fallar; INFO del resultado agregado. Sustituir trazas sin sanitizar en líneas de resolución, caché, llamada y aplicación. No registrar clave de caché ni skills. |
| P0 | `llm/http.py`, `llm/_common.py`, adaptadores y `llm/prompt.py` | En el límite común, categorizar timeout, conectividad, HTTP, configuración, respuesta inválida y límite de salida; medir duración. Cuando esté disponible, registrar status, `finish_reason` normalizado y uso agregado de tokens. No repetir el mismo fallo en cada capa: capa baja clasifica, capa que decide fallback emite el evento operativo; prueba de conectividad emite su propio resultado. Nunca registrar body ni texto de excepción. |
| P0 | `services/rewrite_service.py`, `rewrite/llm_step.py` | Registrar si la mejora IA se omitió, intentó, aceptó o rechazó y si se conservó el resultado determinista; incluir conteos agregados y motivo categórico. Preservar fail-closed y validación de no invención. Sin contenido de draft, hechos, ubicación ni fragmentos. |
| P0 | `services/rewrite_fact_suggestions.py` | Añadir resultado categórico de puertas de consentimiento, llamada y validaciones, con rechazo/fallback y conteos; aprovechar eventos de `reason` existentes solo si los códigos pertenecen a una lista cerrada. Sin enunciados, sugerencias ni identificadores de hechos. |
| P1 | `api/llm_settings.py`, `llm/model_catalog.py`, `llm/settings_store.py` | Prueba de proveedor y catálogo: resultado, duración, fuente `live/curated/fallback`, error categorizado y estado HTTP cuando esté disponible. Para consentimiento, registrar solo decisión de la puerta y tipo de operación cuando se evalúa, sin host, URL ni configuración completa. No alterar el doble consentimiento o su revocación. |
| P1 | `services/resume_service.py`, `services/rewrite_export.py`, `checks/__init__.py` | Señalizar por etapa fallos de parsing, exportación y checks, con formato permitido y categoría cerrada. Revisar `logger.exception` y otras trazas existentes bajo la misma política de privacidad. No capturar archivos, nombres, contenido ni mensajes de error libres. |
| P2 | `frontend/src/api/client.ts`, `main.tsx` | Si la depuración local lo requiere, logger opt-in de desarrollo que emita solo operación, categoría y status; no reportar a backend ni servicio remoto. Excepciones de arranque o recarga de módulos: categoría fija, sin objeto de error. Mantener mensajes de UI actuales. |

La instrumentación no debe registrar el contenido de CV, JD, prompts, respuestas, skills extraídas, hechos, ubicaciones, nombres de archivos, búsquedas, cuerpos, cabeceras, URL/host completos, claves, tokens de autenticación, ni mensajes o trazas de excepciones de terceros; tampoco en DEBUG. Los identificadores de modelo pueden ser personalizados: tratarlos como no confiables y omitirlos salvo que se normalicen mediante catálogo cerrado. Los contadores de tokens son métricas agregadas, no tokens de autenticación. La redacción existente es defensa adicional y no sustituye la lista permitida. Revisar también access logs, errores de librerías y configuración de Uvicorn para que no eludan esta política.

## Implementación y operación

1. Definir esquema y emisor común, correlación y pruebas de privacidad; auditar y migrar eventos existentes, incluidos los emitidos por dependencias y el middleware.
2. Instrumentar scan y salida común de IA; después rewrite, sugerencias, test de proveedor y catálogo. Preservar presupuestos de 20 s remoto y 8 s local, doble consentimiento y respuestas existentes.
3. Documentar en el runbook nombres reales de eventos, ejemplos sintéticos, `docker compose logs backend`, activación y desactivación de DEBUG y límites de retención/rotación gestionados por el driver Docker del entorno. No crear ficheros propios ni registrar en SQLite; no afirmar retención configurada si depende del host.
4. Añadir diagnóstico frontend solo si se verifica una necesidad no cubierta por backend. No incorporar telemetría, métricas externas ni dependencias de servicios.

## Criterios de aceptación y verificación

- En INFO se identifica cada operación relevante, su resultado y duración; una petición y sus eventos internos comparten ID efímero, también bajo concurrencia. Las rutas registradas son plantillas, sin IDs ni query; health no genera ruido habitual y no hay access logs duplicados.
- Casos de proveedor no configurado, consentimiento faltante, timeout, HTTP de error, respuesta inválida, caché fallida y éxito generan categorías y niveles previstos. Un scan sigue funcionando con fallback y rewrite sigue fail-closed; no cambian contratos ni llamadas autorizadas.
- Pruebas con `caplog`/captura de salida para DEBUG e INFO inyectan marcadores únicos en CV, JD, facts, ubicación, nombre de archivo, URL, credenciales, mensajes de excepciones y respuestas de proveedores. Ningún marcador aparece en logs de aplicación, access logs o trazas, tanto en éxito como en fallo. Verificar que el filtro por patrones no es la única protección.
- Probar concurrencia y aislamiento de correlación, normalización de campos desconocidos, nivel inválido, errores inesperados 5xx y ausencia de duplicados. Las pruebas de logs existentes se adaptan al nuevo contrato; ejecutar suites backend de logging, seguridad, scan, LLM y rewrite, más comprobaciones de lint pertinentes.
- Documentar evidencia y cualquier comportamiento de terceros no controlable. La instrumentación no registra contenido personal aunque DEBUG esté activo, ni envía datos adicionales fuera del equipo.

## Fuera de alcance

Cambiar prompts, modelos, algoritmos, consentimiento, resultados de scan/rewrite, políticas de retención del host, dashboards, métricas externas o telemetría. La implementación de esta propuesta requiere una tarea posterior.
