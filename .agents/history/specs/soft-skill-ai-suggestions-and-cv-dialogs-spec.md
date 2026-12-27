---
status: archived
archived_at: 2026-12-27
---

# Sugerencias de IA para habilidades blandas y diálogos de CV adaptables

**Estado:** implementado y desplegado localmente. Consultar la [bitácora](soft-skill-ai-suggestions-progress.md) para las verificaciones.  
**Dependencia:** flujo de CV mejorado del [spec ATS v3](ats-resume-tailoring-overhaul-spec.md).

## 1. Objetivo

- Ayudar a redactar en inglés una frase sobre una habilidad blanda que la persona realmente usó, a partir de una experiencia que reconoce y puede confirmar.
- Mantener accesible la acción final del CV mejorado a zoom normal, en pantallas bajas, en móvil y con texto ampliado.

## 2. Situación actual

- `UserFactForm.tsx` exige elegir una experiencia y escribir una frase para agregar una habilidad blanda. La API valida una frase de 20 a 240 caracteres con una sola habilidad y exige confirmación explícita. El pulido existente actúa al generar otro borrador con hechos copiados y no ayuda a escribir la primera frase.
- `StartPanel.tsx` contiene **Generate** y se renderiza en una página. `ExportConfirm.tsx` es el diálogo de confirmación del paso de exportar o aplicar. Su lista puede crecer sin límite de altura ni una zona de desplazamiento interna. El spec cubre los dos pasos porque el reporte describe un modal con la acción final de generación. El formulario de habilidades también necesita conservar sus acciones visibles al añadir el nuevo bloque de IA.

## 3. Sugerir una frase para una habilidad blanda

### Experiencia de usuario

1. En el formulario de la habilidad, la persona selecciona una experiencia. Aparece el botón secundario **Suggest wording with AI** junto al campo de la frase.
2. Si el campo está vacío, se pide un contexto breve con una pregunta como «¿Qué hiciste en ese trabajo que demuestra esta habilidad?». La persona puede responder con palabras sueltas o una frase en español. Si ya escribió una frase, puede usarla como punto de partida para la sugerencia. El formulario manual sigue disponible sin proveedor o sin consentimiento.
3. La IA devuelve como máximo una frase en inglés que mencione la habilidad solicitada. Se muestra en una vista previa separada. **Use suggestion** la copia al campo editable. Si el campo cambió mientras se generaba, la respuesta queda disponible como vista previa y nunca sobrescribe la edición. Se descarta cuando cambia la habilidad o la experiencia, o se cierra el diálogo.
4. Insertar o editar la frase deja sin marcar la casilla de confirmación. La persona revisa la frase, confirma que describe algo que hizo y pulsa el botón habitual de guardar. La sugerencia por sí sola no modifica el borrador.

**Ejemplo de interacción.** Para *Communication*, la nota «explicaba los cambios de la API al equipo antes de cada entrega» puede producir «Demonstrated communication skills by explaining API changes to the team before each release.» La frase conserva el alcance de la nota y evita atribuir mejoras, liderazgo o métricas que la persona no mencionó.

### Contrato propuesto y validación

| Parte | Diseño |
|---|---|
| Ruta | `POST /api/v1/rewrites/{rid}/facts/suggest`. El nombre es provisional y la ruta respeta las protecciones locales y el control de frecuencia del flujo de CV. |
| Petición | `canonical`, `entry_id` y `context`. El contexto admite 1–500 caracteres tras recortar espacios. El frontend puede tomarlo de la frase existente o del campo de notas. |
| Precondiciones | Borrador actual y editable. Habilidad blanda elegible para una viñeta y una experiencia que pertenece al borrador. Reutilizar la lógica de elegibilidad, proveedor y consentimiento antes de abrir cualquier conexión. |
| Respuesta | `{ "statement": "…" }`. Si falta contexto, el proveedor no responde o la respuesta no supera la validación, devolver un error estructurado que mantenga intacto el texto. |
| Escritura | El endpoint de sugerencia solo lee y no consume un cupo de declaraciones. Guardar sigue pasando por `POST /facts` con el contrato y las validaciones actuales. |

### Alcance de la IA y privacidad

- Pedir al proveedor que reformule únicamente la acción descrita por la persona. Elegir una entrada vincula el hecho a un empleo en la app, pero el nombre, el título y la descripción de ese empleo no se usan como prueba automática de la habilidad.
- Enviar únicamente el nombre de la habilidad y el contexto introducido para esa consulta, con los datos personales y nombres de empleadores detectados enmascarados localmente. Excluir CV completo, oferta, fechas de empleo, identificadores de base de datos y demás declaraciones. Las notas no se guardan ni se incluyen en logs.
- Solicitar la sugerencia por acción explícita. Para proveedores remotos, exigir consentimiento de CV vigente para ese proveedor y host. Antes del primer envío, mostrar qué texto se comparte y enlazar el flujo de consentimiento existente. Actualizar la información sobre qué se envía en Settings, la generación y la documentación.
- Tratar las notas como datos y usar una respuesta estructurada cuando el adaptador la admita. Validar idioma, longitud, habilidad, marcas y las reglas de declaraciones existentes. Comparar entidades, cifras y otras afirmaciones concretas con la nota original, y descartar la sugerencia si añade hechos o si no se puede comprobar su origen. Aplicar esta comprobación incluso si el hecho nuevo figura en otra parte del CV. La confirmación de la persona sigue siendo necesaria porque el verificador no puede determinar por sí solo si una experiencia sucedió.
- Si falta consentimiento, la nota queda disponible para edición manual y el backend realiza cero llamadas al proveedor. Si hay timeout o una respuesta inválida, permitir reintentar o continuar a mano con el texto intacto.

## 4. Acciones visibles durante la generación y exportación

- Reproducir primero el problema en `RewriteStartPage.tsx` / `StartPanel.tsx` y en el diálogo `ExportConfirm.tsx` abierto desde `ExportBar.tsx`. Probar el caso con el bloque de consentimiento de IA desplegado y el diálogo con una lista extensa de declaraciones y habilidades implícitas. Verificar también la llegada desde el reporte.
- En el diálogo, acotar el alto a la ventana útil con márgenes y soporte de `100dvh` con respaldo en `100vh`. Mantener el cuerpo como región desplazable con un pie dentro del diálogo para **Go back** y **Confirm and continue**. El pie puede envolver sus botones cuando no quepan. Permitir el ajuste de texto largo y evitar desplazamiento horizontal de la página.
- Aplicar la misma distribución de cuerpo y acciones al formulario de habilidades, con **Cancel** y **Add** accesibles incluso si se abren la ayuda, la vista previa o los errores.
- En la página inicial, mantener **Generate** en el orden normal de lectura y permitir que se alcance al desplazar la página. Si el reporte de reproducción muestra que el botón queda tapado o inaccesible, ajustar el contenedor que recorta o superpone el contenido. Mantener el bloqueo por consentimiento y el estado de envío.
- Conservar encabezado accesible, foco inicial visible, navegación por Tab dentro del diálogo, cierre con Escape y devolución de foco al control de origen. Verificar que el foco y los mensajes de error puedan desplazarse a la vista sin quedar detrás del pie.

## 5. Plan de implementación

| Fase | Trabajo | Verificación |
|---|---|---|
| 1. Reproducción y diseño adaptable | Localizar el punto exacto del recorte. Ajustar `ExportConfirm`, `UserFactForm` y, si la reproducción lo requiere, `StartPanel` o su contenedor. Compartir estilos si los dos diálogos usan la misma estructura. | Playwright en ventanas cortas y estrechas. Acciones visibles y operables con teclado. |
| 2. Sugerencia en backend | Definir esquemas y ruta. Reutilizar validadores, proveedor, redacción y consentimiento. Agregar comprobaciones de respaldo factual y errores estructurados. | Pruebas con proveedor simulado. Cubrir ausencia de consentimiento, borrador antiguo, intervención maliciosa en la nota, hechos añadidos y ausencia de escrituras. |
| 3. Integración en el formulario | Agregar llamada de IA, estado de carga, vista previa e inserción editable. Mantener el formulario manual, las notas y la confirmación independiente. | Vitest con MSW para sugerencia válida, error, respuesta tardía, edición manual, cambio de experiencia y confirmación. |
| 4. Integración y despliegue | Actualizar la guía del CV y los avisos de consentimiento. Ejecutar suites de API, verificación, frontend y Playwright. Reconstruir y recrear ambos servicios en Docker después de implementar. | Comprobar salud por Nginx. Usar datos sintéticos y un proveedor simulado en las pruebas de integración. |

## 6. Criterios de aceptación

- Una persona puede aportar una nota breve en español y recibir una frase editable en inglés para la habilidad seleccionada. El campo de texto se conserva ante errores y no cambia hasta que la persona pulsa **Use suggestion**.
- Cambiar una frase insertada o su experiencia exige volver a confirmar su veracidad. La sugerencia no se añade al CV ni altera el borrador hasta guardar el hecho por el flujo habitual.
- Un proveedor que inventa una cifra, cliente, responsabilidad o resultado produce una sugerencia descartada. Las pruebas de privacidad verifican que el JSON saliente excluye claves, identidad, contexto ajeno, identificadores y datos de otras experiencias. Sin consentimiento remoto hay cero llamadas.
- En una ventana de **360 × 640** y en una de escritorio de **1280 × 600**, con zoom normal, es posible iniciar la generación y completar la exportación o aplicación aunque el diálogo tenga al menos 12 elementos y textos largos.
- Con zoom del navegador al **200 %** en la revisión manual, tanto los campos como las acciones siguen siendo alcanzables. Las pruebas automatizadas cubren además altura reducida, Tab, Shift+Tab, Escape y contenido desplazable.
- Las pruebas de exportación y generación existentes siguen pasando. El ajuste visual no altera la revisión de cambios, el consentimiento ni el contenido exportado.

## 7. Fuera de alcance

Sugerir que la persona posee una habilidad que no declaró, autocompletar con hechos tomados solo de la oferta, guardar automáticamente la respuesta del proveedor o cambiar el proveedor configurado.
