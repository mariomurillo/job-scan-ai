---
status: archived
archived_at: 2026-12-27
created: 2026-12-27
scope: docs
ci_pipelines:
  - docs
ci_test_targets: []
requires_docker_smoke: false
---

# Spec: ejecución eficiente de tareas con agentes y CI

## Problema y objetivo

La entrega de logging requirió varias rondas de delegación, lecturas extensas, consultas de estado y ejecuciones repetidas de CI. La conversación no proporciona un desglose por llamada ni una forma de atribuir un porcentaje concreto del límite de uso a cada paso. Sí se observaron agentes lanzados inicialmente con un modelo distinto al solicitado, delegaciones que agotaron su presupuesto antes de editar y commits adicionales mientras había CI en curso.

Definir un flujo verificable que reduzca trabajo repetido y volumen de contexto sin sacrificar corrección, seguridad, pruebas obligatorias ni las instrucciones del usuario. Esta propuesta regula la coordinación; no afirma que una reducción concreta de tokens o del límite de uso esté garantizada.

## Alcance y cambios propuestos

1. **Preparación única y proporcional.** Al comenzar, identificar objetivo, alcance, restricciones, estado del repositorio y skills aplicables; consultar primero el contexto y los archivos necesarios. Separar la implementación en tareas no solapadas y definir los criterios de cierre antes de delegar. Reabrir el plan si nueva evidencia cambia el alcance; no repetir la exploración ya realizada sin motivo.
2. **Delegación con intención.** Crear subagentes solo cuando la instrucción vigente lo permita y exista un beneficio concreto. Verificar el modelo solicitado y su disponibilidad antes de lanzarlos; no prometer un modelo distinto al realmente usado. Cada encargo identifica archivos, tarea, restricciones, límite de llamadas del skill aplicable, salida concisa y comprobación esperada. Para agentes de implementación, reservar capacidad para editar y reportar; si no alcanza, el coordinador integra o divide el trabajo. No tratar una nueva asignación como autorización para eludir un límite por agente. Si no se puede medir el cumplimiento, declararlo.
3. **Contexto y salidas acotados.** Priorizar búsquedas dirigidas (`rg`, consultas al índice y lecturas por secciones), agrupar operaciones independientes y limitar resultados. Pasar a los subagentes solo el contexto necesario, respetando la configuración de la plataforma. Solicitar hallazgos accionables con rutas y estado de verificación; evitar repetir documentos completos, dumps de herramientas o logs crudos. Consultar detalles de errores solo cuando un resumen no baste. Los límites de salida no deben ocultar fallos o impedir inspecciones necesarias.
4. **CI remoto como cierre.** El coordinador prepara implementación, pruebas, documentación y cambios de spec antes de subir una versión candidata, y delega la validación al skill `ci-pipeline-verification`. Usar GitHub Actions por defecto conforme a ese skill; no sustituir un bloqueo remoto por CI local sin autorización del usuario. Evitar commits que cancelen ejecuciones en curso cuando sea razonablemente posible, sin retrasar correcciones necesarias. Esperar el resultado agregado y consultar detalles solo ante fallos. Verificar SHA y jobs requeridos; repetir el pipeline cuando haya cambios que invaliden la evidencia. Evitar polling frecuente y no duplicar ejecuciones de agentes.
5. **PR y cierre de spec.** Preparar un PR listo para revisión cuando el alcance y la validación lo permitan; usar draft cuando esté realmente incompleto o se solicite, explicando el motivo. No fusionar ni publicar sin autorización. Al cerrar una spec, evaluar sus criterios una sola vez con evidencia; usar `archive-spec` cuando corresponda y crear seguimiento para pendientes conforme a ese skill. Mantener un único responsable del índice y las acciones finales del proyecto.
6. **Medición honesta.** Cuando el entorno proporcione métricas, comparar uso antes/después de una tarea acotada y registrar fuente, periodo, modelo y alcance observables, incluidos subagentes si el indicador los incluye. Separar tokens de modelo, consumo de límites de cuenta y tiempo/cómputo de GitHub Actions. Cuando no exista desglose, comunicar que no se conoce el costo por fase; no atribuir porcentajes ni prometer ahorros. Evitar registrar prompts, credenciales o información privada en la medición.

## Criterios de aceptación

- Una tarea de ejemplo produce una partición de trabajo con rutas, límites y verificaciones; si el usuario solicita un modelo, la selección se comprueba antes del lanzamiento.
- Las instrucciones propuestas contemplan solicitudes explícitas del usuario, permisos del entorno y verificaciones obligatorias; ninguna regla de eficiencia exige omitir trabajo o comprobaciones necesarias.
- Una revisión de los cambios muestra lecturas dirigidas, resúmenes acotados y manejo explícito de resultados truncados o fallos; no se confunde una ejecución de CI cancelada, obsoleta u omitida con una aprobación.
- El flujo de cierre distingue PR listo de draft, mantiene la protección de `main`, y aplica `archive-spec` y la creación de seguimiento cuando proceda.
- Las conclusiones de medición distinguen evidencia observada de hipótesis y no exponen datos sensibles ni afirman ahorros no medidos.

## Contrato de verificación

| Criterio | Pipeline | Job / objetivo | Tipo |
| --- | --- | --- | --- |
| Rutas, enlaces y límites de documentación e índice | `docs` | `CI/Docs & Context Index` | automated |
| Encargos de ejemplo, presupuesto por agente, decisión de draft y tratamiento de bloqueos | N/A | Revisión de escenarios contra los skills vigentes y las instrucciones de mayor prioridad | manual_only |
| Comparación de uso antes/después | N/A | Métricas disponibles en la cuenta o cliente; declarar ausencia de desglose cuando corresponda | manual_only |

La implementación se valida con `ci-pipeline-verification` en GitHub Actions; registrar SHA o `run_id`, modo, fecha y resumen de jobs. La medición de consumo no es condición para reportar una cifra si el producto no proporciona datos verificables.

## Fuera de alcance

Modificar la cuota o sus mecanismos, garantizar una reducción porcentual de consumo, cambiar la protección de ramas, imponer un modelo sin petición del usuario, enviar telemetría o registrar datos privados. No implementar las mejoras como parte de la creación de esta spec.

## Evidencia de cierre

Implementación fusionada en PR #4 (`7b7951c`); GitHub Actions `docs` aprobó para `a1de2b8` (run 52207118980). Las reglas permanentes están en `.agents/skills/agent-efficiency/SKILL.md`. No se dispone de métricas atribuibles por fase, por lo que no se declara ahorro.
