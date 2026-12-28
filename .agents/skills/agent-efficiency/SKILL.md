---
name: agent-efficiency
description: Coordinate agent tasks with proportional context, honest measurement and evidence-based CI and spec closure.
---

# Ejecución eficiente de tareas con agentes y CI

## Preparación y delegación

Identifica objetivo, alcance, restricciones, estado del repositorio, skills y criterios de cierre antes de repartir trabajo. Divide tareas sin solapamientos; revisa el plan cuando cambie la evidencia. Delega solo cuando lo permitan las instrucciones vigentes y haya un beneficio concreto. Si el usuario pide un modelo, comprueba su disponibilidad y selecciona el modelo y esfuerzo solicitados antes del lanzamiento; comunica cualquier bloqueo sin afirmar otro modelo.

Cada encargo identifica rutas, tarea, restricciones, límite de llamadas aplicable, salida concisa y comprobación. Reserva llamadas para editar y reportar; si no alcanza, divide o integra el trabajo. No uses una nueva asignación para eludir un límite por agente; declara si no puede verificarse el conteo. Comparte solo el contexto necesario.

Usa búsquedas dirigidas y agrupa consultas independientes. Limita resultados sin ocultar errores ni evidencia necesaria; investiga truncamientos y fallos con consultas acotadas. El coordinador integra y es responsable de CI y del índice.

## CI, PR y cierre

Prepara implementación, pruebas, documentación y cambios de spec antes de subir la candidata. Aplica `ci-pipeline-verification`: GitHub Actions es el modo predeterminado y un bloqueo remoto no autoriza sustituirlo por CI local. Evita ejecuciones duplicadas, consultas frecuentes y cancelaciones evitables; investiga fallos cuando sea necesario. Verifica SHA y jobs requeridos: una ejecución cancelada, obsoleta o con jobs omitidos no es aprobación. Repite la validación si cambios posteriores invalidan la evidencia.

Prepara un PR listo para revisión cuando alcance y validación estén completos; usa draft cuando esté incompleto o se solicite y explica el motivo. No fusiones ni publiques sin autorización. Evalúa el cierre de la spec con evidencia y aplica `archive-spec` cuando corresponda, incluido seguimiento para pendientes.

## Medición

Registra solo métricas verificables, con fuente, periodo, modelo y alcance, incluidos subagentes si se conoce. Distingue tokens, límites de cuenta y tiempo o cómputo de GitHub Actions. Si no hay desglose por fase, indícalo; no atribuyas porcentajes ni prometas ahorros. No registres prompts, credenciales ni datos privados.
