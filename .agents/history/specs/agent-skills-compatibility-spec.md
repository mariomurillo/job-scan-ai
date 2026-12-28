---
status: archived
archived_at: 2026-12-27
---

# Spec: aplicación de skills en Codex y subagentes Luna

Estado: implementado, 2026-12-27 (verificado en los cuatro `SKILL.md` y `.agents/README.md`). Alcance: instrucciones y verificación de los cuatro skills de `.agents/skills/`; no cambia la aplicación.

## Diagnóstico

Los cuatro skills figuran en el catálogo proporcionado a esta sesión de Codex. Eso permite descubrirlos, pero no prueba que se hayan leído o aplicado en sesiones anteriores ni que cada subagente los cargue automáticamente. El coordinador debe seleccionar y leer los skills pertinentes; cada subagente debe recibir las reglas aplicables y, cuando sea necesario, leer el archivo correspondiente. No se exige aplicar skills ajenos a la tarea.

`subagent-two-turn-limit` limita expresamente `invoke_subagent` y presupone herramientas `edit_file`/`write_file`; Codex usa `spawn_agent` y sus tareas pueden ser de lectura. El documento no establece cómo contar llamadas agrupadas o qué hacer si no cabe una verificación. No hay evidencia en ese archivo de que su restricción abarque automáticamente `spawn_agent` ni de que un límite escrito sea una restricción técnica impuesta por el ejecutor.

`project-context` manda reconstruir el índice tras cambios, incluso de documentación; su comando escribe en `.agents/context/`. `archive-spec` aplica a specs terminadas o sustituidas, no a esta propuesta. `docker-rebuild-after-changes` excluye documentación sin efecto en runtime. Las operaciones sujetas a permisos y las instrucciones de mayor prioridad siguen prevaleciendo.

## Cambios propuestos

1. Generalizar `subagent-two-turn-limit` a los mecanismos de delegación disponibles, incluidos `invoke_subagent` y `spawn_agent`, sin asumir que utilizan las mismas herramientas. Definir el presupuesto con precisión: dos llamadas a herramientas emitidas por cada subagente, contando una llamada de orquestación como una llamada aunque agrupe operaciones internas; la respuesta final no cuenta. Si la plataforma ofrece una métrica diferente, documentar la equivalencia o informar que el límite no puede verificarse. No sacrificar verificaciones obligatorias: dividir la tarea, dar contexto suficiente o devolver el trabajo incompleto al coordinador.
2. Reemplazar la plantilla única por variantes de lectura y de implementación. La primera permite inspección y reporte sin editar; la segunda agrupa cambios y una comprobación adecuada. El coordinador debe indicar archivos, objetivo, presupuesto y reglas pertinentes en cada encargo, y mantener responsabilidad por integrar y verificar el resultado. Evitar prohibir exploración necesaria para un resultado fiable.
3. Aclarar en `project-context` que cada agente aplica el flujo proporcional a su encargo: el coordinador puede facilitar contexto ya leído, y un subagente consulta fuentes adicionales cuando su trabajo lo requiera. El índice se reconstruye una vez por el coordinador después de los cambios, cuando exista permiso; si no, se informa la limitación.
4. Aclarar en `archive-spec` y `docker-rebuild-after-changes` que el coordinador es responsable de ejecutar o delegar la acción final cuando se cumpla el disparador, evitando ejecuciones concurrentes duplicadas. Mantener la exclusión de documentación sin efecto en runtime y respetar autorización y permisos del entorno.
5. Documentar en `.agents/README.md` el descubrimiento, selección y transmisión de skills, distinguiendo catálogo disponible, lectura y aplicación real. No prometer carga automática ni observabilidad de sesiones pasadas. Mantener las instrucciones neutrales respecto al modelo, incluidas Gemini y Luna.

## Criterios de aceptación

- Una revisión de solo lectura con un subagente Luna recibe una instrucción de alcance y presupuesto compatible con sus herramientas y no se le ordena editar.
- Una tarea de implementación recibe reglas relevantes y verificación concreta; el coordinador revisa resultados y ejecuta los pasos globales una sola vez.
- Una spec terminada activa el flujo de archivado; un cambio runtime activa la reconstrucción Docker; un cambio solo documental no activa Docker. Los bloqueos de permisos se reportan.
- La documentación distingue disponibilidad, selección y cumplimiento observado, sin garantizar ejecución automática ni el cumplimiento histórico de otros agentes.
- Verificar ejemplos y rutas con inspección de los `SKILL.md`, y ejecutar `backend/.venv/bin/python scripts/build_context_index.py --check` cuando `.agents/context/` sea escribible. Registrar errores y limitaciones sin afirmar que el chequeo pasó.

## Fuera de alcance

Modificar código de la aplicación, forzar el uso de un modelo concreto, garantizar mediante texto un límite técnico o reescribir trabajo existente del usuario. La implementación de esta propuesta requiere acceso de escritura a `.agents/`.
