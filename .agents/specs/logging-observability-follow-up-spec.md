# Spec de seguimiento: logging y observabilidad

Estado: propuesta, 2026-12-27. Origen: [spec de logging finalizada y archivada](../history/specs/logging-observability-spec.md). El usuario dio por finalizada esa entrega y solicitó registrar por separado lo que falta; el cierre no afirma que cada criterio anterior se haya cumplido.

## Contexto y alcance

Ya existen logging por niveles, correlación mediante IDs efímeros, eventos de scan, rewrite y llamadas IA, y un runbook de operación. En la entrega anterior se ejecutaron 284 pruebas enfocadas; una suite ampliada tuvo 1.596 pruebas aprobadas, tres fallos por expectativas antiguas y tres casos esperados como fallidos; los tres fallos se corrigieron y pasaron individualmente. Docker se reconstruyó y se verificaron backend y frontend. No se repitió la suite ampliada completa tras ajustar las pruebas.

Completar y verificar las partes aún abiertas sin cambiar el consentimiento, resultados de análisis ni garantías de privacidad. Confirmar el estado en código y pruebas antes de implementar: las observaciones siguientes indican trabajo identificado, no una auditoría exhaustiva ni una afirmación de que cada mecanismo falte por completo.

## Pendientes

1. **Esquema y cobertura**: definir y aplicar un contrato uniforme de eventos y campos permitidos, con hora UTC, operación, etapa, resultado, duración y correlación cuando correspondan. Normalizar valores no reconocidos y revisar coherencia de niveles y resultados HTTP, evitando duplicados. Mantener la salida local y INFO por defecto.
2. **Diagnóstico IA**: revisar el límite HTTP común y todos los flujos de scan, rewrite, sugerencias, prueba de proveedor y catálogo. Completar, donde falte, clasificación segura de fallos, duración, estado y razón de fallback, así como `finish_reason` normalizado cuando esté disponible; asegurar que una sola capa registre cada fallo operativo. No registrar prompts, respuestas, excepciones libres, modelos personalizados ni URLs.
3. **Privacidad integral**: auditar eventos existentes y emisiones de dependencias, access logs y errores. En INFO y DEBUG probar marcadores únicos para CV, vacantes, hechos, ubicación, nombre de archivo, búsqueda, URLs, credenciales, mensajes de excepciones y respuestas IA en éxito y fallos. La redacción por patrones no sustituye la lista permitida. Verificar que ningún contenido sensible ni ID persistente termine en logs.
4. **Comprobaciones de comportamiento**: probar proveedor desactivado, consentimiento faltante, timeout, error HTTP, respuesta inválida, fallo de caché, éxito y fallback determinista; probar aislamiento concurrente de correlación, rutas parametrizadas, salud silenciosa, niveles inválidos, 5xx y ausencia de eventos duplicados. Confirmar que rewrite sigue fail-closed y no cambia el contrato de la API.
5. **Cobertura y operación**: ejecutar las suites pertinentes de logging, seguridad, scan, LLM, rewrite y API y el lint aplicable; documentar resultados y cualquier límite de terceros. Revisar el runbook contra los eventos realmente emitidos y documentar cómo se gestiona retención en Docker. Evaluar frontend solo si existe una necesidad de diagnóstico no cubierta por backend; no incorporar telemetría.

## Criterios de aceptación

- Los eventos instrumentados cumplen el esquema y niveles definidos; no muestran contenido sensible ni IDs persistentes en pruebas a INFO y DEBUG.
- Los fallos de IA y sus fallbacks son identificables y categorizados de forma segura; scan y rewrite conservan sus resultados y garantías existentes.
- Las pruebas anteriores, concurrencia y pruebas pertinentes del backend pasan; se registra cualquier limitación real de herramientas o terceros sin presentar trabajo no verificado como terminado.
- El runbook refleja la implementación y el despliegue local se verifica tras cambios de runtime.

## Fuera de alcance

Cambiar modelos, prompts o algoritmos de negocio, habilitar telemetría, imponer retención en el host o agregar servicios externos.
