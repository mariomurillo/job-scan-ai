---
status: archived
archived_at: 2026-12-27
---

# Sugerencias de habilidades blandas con contexto del CV y verificación de guardado

**Estado:** implementado y desplegado localmente. Consultar la [bitácora](soft-skill-context-progress.md) para las verificaciones.  
**Antecedente:** [sugerencias de IA para habilidades blandas](soft-skill-ai-suggestions-and-cv-dialogs-spec.md).

## 1. Problema y objetivo

Se observó una solicitud de sugerencia que respondió HTTP 200 y varios intentos posteriores de agregar el hecho que respondieron HTTP 422. La sugerencia actual valida la frase aislada. Al guardar, `rewrite_facts.add_fact()` también aplica el límite y los duplicados, reconstruye el borrador, revalida sus hechos e intenta conservar las decisiones y ediciones anteriores. El aviso `fact_rejected` puede salir de esa segunda etapa. El código exacto de la comprobación interna del incidente queda por reproducir.

El proveedor recibe hoy solo la habilidad y la nota redactada. Eso reduce la exposición de datos, pero le impide distinguir la experiencia elegida y su vocabulario del resto del historial. La mejora debe darle el contexto pertinente y comprobar, antes de mostrar la frase, que se puede agregar al borrador actual. Si el usuario cambia la frase o el borrador cambia entre la vista previa y el guardado, el backend vuelve a verificar.

## 2. Evidencia y límites

| Fuente | Uso permitido |
|---|---|
| Nota aportada por la persona | Evidencia de lo que declara haber hecho en la experiencia seleccionada. La acción puede ser nueva para el CV y requiere confirmación explícita antes de guardarla. |
| Viñetas de la experiencia seleccionada | Vocabulario y hechos ya existentes que ayudan a entender la nota. No prueban que la persona utilizó la habilidad ni amplían por sí solas la acción declarada. |
| Otras experiencias, resumen y oferta | Se pueden consultar localmente para validar nombres de habilidades, evitar duplicados y verificar el borrador completo. Se excluyen del contexto enviado al proveedor para esta operación. |
| Respuesta de la IA | Texto editable propuesto. No constituye evidencia y no se agrega automáticamente. |

Ejemplo de regresión sintética. Para **Communication**, la nota dice «Me comuniqué con las partes interesadas y con personas de mi equipo y de otros equipos para implementar requisitos del negocio». La frase puede expresar esa acción y su propósito aunque el CV original no mencione esa comunicación. Quedan fuera resultados, cifras, clientes, liderazgo, alcance o fechas que la persona no haya declarado o que no puedan atribuirse a esa experiencia. La app debe describir la tarea sin tratar «business requirements» como una segunda habilidad que se intenta agregar. Si el validador detecta esa segunda habilidad, una reformulación permitida es «requirements from the business».

## 3. Contexto enviado y consentimiento

1. El backend resuelve la experiencia a partir de `entry_id` y del modelo actual. Selecciona como máximo tres fragmentos de sus viñetas originales relacionados con la nota, con un límite inicial de 800 caracteres en total. Prioriza coincidencia léxica con la nota o la habilidad y usa el orden original como desempate. Si la selección no es útil o no supera la redacción, continúa con la nota sola. Ajustar el límite con pruebas si el corpus muestra una necesidad concreta.
2. El contenido saliente admite únicamente la habilidad, la nota y los fragmentos seleccionados. Reutilizar la redacción local de nombres, empleadores y contactos. Excluir identificadores, referencias internas, títulos de otras experiencias, fechas, lugares, notas ajenas, declaraciones anteriores y la descripción de la oferta. Tratar tanto los fragmentos como la nota como datos, incluso si incluyen frases que parecen instrucciones.
3. Mostrar qué se enviará antes de la primera solicitud con ese alcance. La interfaz ofrece **Usar fragmentos de la experiencia seleccionada**, con una vista previa del texto redactado, y **Usar solo mi nota**. Para un proveedor remoto se comparte la experiencia únicamente por elección explícita y con consentimiento de CV vigente para ese proveedor y host. Reutilizar el flujo de Settings y actualizar sus avisos. Para proveedores locales, informar que el procesamiento se hace en el equipo.
4. Usar el mismo constructor de contexto para la vista previa y el envío. Si cambian experiencia, proveedor, consentimiento o versión del borrador, invalidar la vista previa y recalcular antes de enviar. No persistir la nota, el prompt ni las propuestas rechazadas. Los logs solo registran etapa, código y métricas operativas sin texto del CV.

## 4. Una sola verificación para vista previa y guardado

1. Separar en `rewrite_facts.py` y `rewrite_service.py` la preparación de un hecho y su efecto sobre el borrador de la escritura en base de datos. Reutilizar `validate_fact()`, la reconstrucción, la revalidación, la conservación de decisiones y las comprobaciones del borrador y de la exportación. El cálculo de vista previa debe trabajar con copias y carecer de `commit`, mutaciones del borrador almacenado y llamadas de IA adicionales. La confirmación se comprueba únicamente al guardar. Una comprobación en memoria nunca cuenta como confirmación.
2. Tras recibir una frase de la IA, validar su formato, la habilidad elegida y la fidelidad al contexto. A continuación, simular su inserción con la experiencia, las opciones, los hechos, la ubicación y las decisiones actuales. Confirmar que la frase propuesta queda como una viñeta efectiva en la experiencia correcta y que el borrador resultante se puede verificar para exportación. Cualquier redacción de respaldo sigue el mismo camino. Si una limpieza determinista modifica la frase, mostrar el texto que se va a verificar o presentar el cambio por separado para revisión.
3. Si falla una condición corregible de la frase, permitir una reformulación guiada dentro del presupuesto actual. Enviar al proveedor solo el motivo en forma de código y el mismo contexto aprobado. Volver a ejecutar la verificación completa. Si el conflicto pertenece al estado del borrador, devolver un error específico y evitar otra llamada. Conservar la nota y la frase manual.
4. Proponer en la respuesta de `/facts/suggest` un resultado verificable ligado a la revisión del borrador. Al confirmar y guardar, volver a ejecutar el mismo cálculo con el texto exacto y el estado vigente, incluso si se usó la sugerencia sin editar. Si el usuario cambió el texto, borrar el estado de «verificada para este borrador» y verificar la nueva versión al guardar. Si otra pestaña cambió el borrador, comprobar la revisión en la escritura para evitar sobreescribir esas decisiones. Guardar una sola vez y devolver un aviso de revisión desactualizada cuando corresponda.
5. Compartir validación y mensajes entre sugerencias y entrada manual. Conservar el aviso anterior para clientes existentes cuando sea necesario, pero devolver códigos estables por razones accionables como experiencia inválida, límite, duplicado, segunda habilidad, hecho rechazado en la reconstrucción y conflicto con una decisión anterior. Sustituir el mensaje «using only what your resume already says» por una explicación que admita la nota confirmada como evidencia nueva, sin exponer el prompt ni la respuesta descartada.

## 5. Plan para subagentes Luna

| Responsable | Entregable y orden |
|---|---|
| Luna · verificación y guardado | Reproducir un 200 de sugerencia seguido de un 422 al agregar, con un fixture sintético y códigos de la reconstrucción. Extraer el cálculo común de vista previa y guardado. Probar atomicidad, preservación de hechos y decisiones, exportación y cambios concurrentes. Definir su interfaz antes de que el siguiente agente la conecte. |
| Luna · contexto e IA | Implementar la selección y redacción de evidencia, el contrato de vista previa de lo que se comparte, el control de consentimiento remoto y la reformulación guiada. Probar payloads con un proveedor simulado y conectar el cálculo común cuando esté disponible. |
| Luna · interfaz y recorrido integral | Implementar las opciones de contexto, la vista previa redactada, los avisos en Settings y los errores accionables. Cubrir en Playwright la nota en español hasta guardar y exportar. Mantener el pie del diálogo accesible a 360 × 640. |
| Integración | Mantener una bitácora Markdown con cambios, comandos y pendientes por fase. Ejecutar suites completas con datos temporales. Reconstruir y recrear las dos imágenes Docker y comprobar el frontend y la nueva ruta por Nginx. |

## 6. Criterios de aceptación

- Una nota en español para **Communication** con acciones nuevas aporta evidencia. El recorrido con un proveedor simulado produce una frase en inglés, la inserta tras confirmación, la conserva exactamente una vez en la experiencia elegida y la exporta.
- En un borrador sin cambios, cada sugerencia «verificada» se puede guardar sin una discrepancia de validación. Las pruebas reproducen un conflicto de reconstrucción que la frase aislada habría superado y comprueban que se resuelve o se informa antes de mostrarla como válida.
- Ninguna vista previa guarda un hecho, consume un cupo, confirma una declaración ni cambia los estados de revisión. Una edición posterior, dos pestañas en paralelo, un borrador bloqueado o un cambio de proveedor o experiencia se manejan con respuestas que preservan las ediciones previas.
- El usuario ve el alcance que aprueba. Las pruebas del payload distinguen nota sola de nota con fragmentos y verifican consentimiento remoto vigente, redacción, ausencia de otros empleos y cero llamadas cuando falte consentimiento. Una instrucción pegada dentro de una nota o viñeta no altera la tarea ni los campos enviados.
- Si la IA añade hechos, menciona otra habilidad o devuelve texto incompatible con el borrador, la frase no se anuncia como verificada. Si la reformulación no funciona, la interfaz explica el motivo y mantiene disponible el formulario manual.
- El proveedor real se prueba con datos del usuario solo mediante su acción explícita en la interfaz. Las pruebas automatizadas usan datos sintéticos y proveedores simulados.
