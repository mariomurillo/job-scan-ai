---
status: archived
archived_at: 2026-12-27
---

# Bitácora de sugerencias de IA y diálogos de CV

[Spec de implementación](soft-skill-ai-suggestions-and-cv-dialogs-spec.md)

## Estado al iniciar

Los cambios del overhaul ATS y de SQLite ya estaban en el árbol de trabajo, junto con el nuevo spec. Conservar esos cambios. El backend y frontend corren en Docker y cada imagen debe reconstruirse para incorporar cambios de código.

## Contrato acordado para trabajar en paralelo

`POST /api/v1/rewrites/{rid}/facts/suggest` recibe `{canonical, entry_id, context}` y devuelve `{statement}`. No guarda ni confirma hechos. Reutiliza códigos de proveedor, consentimiento y reescritura existentes. Los errores de contexto o respuesta deben dejar utilizable el formulario manual.

## Tareas de Luna

- Backend. Modelos de petición y respuesta, endpoint, permisos, privacidad, verificación y pruebas de API.
- Formulario. Cliente, estado de sugerencia y revisión en UserFactForm, mensajes y pruebas.
- Diálogos. Estilos, accesibilidad, revisión de generación y pruebas de ventana reducida. Coordinar el reparto de UserFactForm con el agente del formulario.

## Cómo retomar si se corta

Leer esta bitácora de abajo hacia arriba y ejecutar `git status --short`. Los avances quedan como cambios en el workspace. Verificar qué archivos están integrados y continuar desde el primer paso pendiente. Los agentes deben guardar sus avances parciales por escrito. Después de integrar, ejecutar las suites, reconstruir las dos imágenes, recrear los servicios y verificar el proxy de Nginx y el flujo con pruebas sintéticas.

## Avances

### Formulario — 2026-12-26

- Añadido cliente frontend para `POST /rewrites/{rid}/facts/suggest` con cuerpo limitado a `{canonical, entry_id, context}` y respuesta tipada `{statement}`. La operación no altera la consulta ni el borrador.
- `UserFactForm` ofrece contexto editable, aviso de privacidad y enlace a Settings. Usa la frase existente como contexto inicial; con el campo vacío solicita una nota. La respuesta aparece separada hasta pulsar **Use suggestion**.
- Una edición manual conserva prioridad sobre respuestas pendientes; al cambiar la experiencia se invalida la petición y se borra la vista previa. Insertar o editar una frase, o cambiar de experiencia, desmarca la confirmación.
- El formulario usa la estructura compartida de diálogo con cuerpo desplazable y pie de acciones persistente.
- Pruebas focalizadas de `UserFactForm.test.tsx`: 12 pasaron, incluida respuesta tardía al cambiar de experiencia. `npm run typecheck` pasó. Sin Docker.

### Formulario — auditoría 2026-12-27

- El control de IA aparece solo para habilidades blandas. El envío se desactiva sin una experiencia seleccionada; contexto vacío se valida localmente y no genera una petición.
- Al cambiar de experiencia se descarta cualquier respuesta en curso, se libera el estado de carga y se borra la nota para que no se use accidentalmente con otro empleo. Editar la nota durante una petición también invalida esa respuesta. Cambiar la habilidad limpia y reinicia el formulario.
- El consentimiento remoto muestra un mensaje específico para la habilidad y nota, y el enlace a Settings abre en otra pestaña para conservar el formulario. Proveedor ausente o fallo permite seguir con edición manual sin cambiar la frase ni guardar hechos.
- Verificaciones: 15 pruebas focalizadas de `UserFactForm.test.tsx` y `npm run typecheck` pasaron. Sin Docker.
Backend inicio: añadido contrato Pydantic estricto y ruta `POST /rewrites/{rid}/facts/suggest`; reutiliza guard local, rate limiter, borrador editable/current y gate de proveedor/consentimiento. Próximo: completar servicio de sugerencias efímeras, pruebas simuladas y revisión de privacidad/verificación.

### Diálogos — fase 1

- `ExportConfirm` usa `DialogLayout.module.css`: alto acotado a la ventana (`100vh` con `100dvh`), lista en cuerpo desplazable y pie persistente con botones que pueden envolver. Mantiene el encabezado etiquetado, foco inicial, ciclo Tab/Shift+Tab, cierre con Escape y devolución del foco al control que abrió el diálogo.
- `StartPanel` mantiene Generate en el flujo normal y aplica `min-width: 0` con acciones que envuelven; no se agregó una altura fija ni un contenedor que oculte el contenido.
- Se compartió la interfaz CSS `overlay`, `dialog`, `dialogHeader`, `dialogBody` y `dialogFooter` con el agente de UserFactForm para que la use en su markup.
- Se añadió un caso Playwright a 360 × 640 que comprueba la llegada a Generate, scroll interno de una confirmación larga, visibilidad de ambos botones, ciclo de foco y Escape.
- Verificación: `npm run build` pasó tras la integración de UserFactForm. El E2E de ventana baja está escrito y arrancó los servicios en puertos alternos, pero Chromium no pudo iniciar porque falta el ejecutable `chromium_headless_shell-1148`; se informó a root para correrlo cuando termine esa instalación. No se usó Docker.
Backend: endpoint y schemas implementados. El servicio valida elegibilidad soft/bullet y pertenencia de entrada, reutiliza control de draft y proveedor/consentimiento, enmascara nombres/contacto antes de enviar solo habilidad + contexto, aplica formato/keyword/idioma/reglas de facts, contrasta cifras/fechas/nombres/claims de liderazgo y resultados con la nota, rechaza placeholders y no persiste. Añadidas pruebas API simuladas para redacción, sin escrituras, consentimiento, métrica y claims inventados. Falta ejecutar suite: el primer pytest no pudo importar el app global porque SQLite intentó abrir su ruta predeterminada fuera del workspace; siguiente paso usar DATA_DIR temporal o variable de entorno y resolver hallazgos.
Backend verificado: `cd backend && .venv/bin/pytest -q tests/api/test_rewrite_fact_suggestions.py` → 4 passed; Ruff check de los cuatro archivos backend modificados → limpio. Permití tokens de entidad señalados por el validador previo solo cuando aparecen literalmente en el contexto de esta sugerencia, ya que el contexto es la evidencia; cifras, fechas, entidades y claims de liderazgo/resultados siguen fallando cerrado.

### Reanudación del 27 de diciembre

- Se reprendió con los tres agentes Luna. La suite anterior reportó 2167 pruebas backend y 208 frontend aprobadas. La regla final de sugerencias exige pasar el mismo validador de guardado, sin excepciones para entidades externas. Se verificaron cinco pruebas focalizadas, incluida una nota en español y el guardado posterior.
- Chrome instalado reemplaza al Chromium incompleto para E2E. El adaptador OpenAI-compatible usa JSON object en vez de JSON schema. Se actualizó el proveedor de pruebas para reconocer la solicitud también en ese modo. Pendiente verificar E2E nuevamente y desplegar las imágenes nuevas.
- Chrome confirmó el flujo UI → API → proveedor simulado → revisión → guardado. Se añadió en Settings el consentimiento separado para texto de CV y notas de habilidades, con prueba de que se guarda por separado y se desmarca al cambiar la URL. Suite frontend al integrar Settings y el formulario: 211 aprobadas. Typecheck y ESLint aprobaron.

### Diálogos — corrección de E2E (2026-12-27)

- Corregí el caso de confirmación corta: la prueba estaba exportando sin hechos de usuario y por eso nunca abría `ExportConfirm`. Ahora prepara 12 hechos sintéticos permitidos mediante la API pública, vuelve a cargar el borrador y comprueba el scroll real del cuerpo. El selector del cuerpo usa el primer `div` directo (el segundo era el pie).
- La comprobación del DOCX cambió de regex con límites de palabra a `toContain("AWS")`; el contenido sí incluía AWS y la forma anterior fallaba por cómo el texto aparece concatenado al aplanar el XML.
- Validación en Chrome local con puertos 5176/8003/8792: `rewrite-facts.spec.ts` completo, 4/4 pasaron; `tsc --noEmit -p e2e/tsconfig.json` también pasó. No se usó Docker.
- Pasaron 5 E2E en Chrome, incluido el guardado de la frase sugerida y la confirmación de exportación con 12 elementos. Se probaron 360 × 640, 1280 × 600 y 640 × 360 píxeles CSS. El último representa el espacio efectivo de una ventana de 1280 × 720 al 200 %, sin usar el control de zoom del navegador.
- Para repetir con Chrome instalado: `cd e2e && E2E_BROWSER_CHANNEL=chrome E2E_FRONTEND_PORT=5177 E2E_BACKEND_PORT=8004 FAKE_LLM_PORT=8793 npm test -- tests/rewrite-soft-skill.spec.ts tests/rewrite-facts.spec.ts`. Las pruebas usan una base temporal y un proveedor simulado.
Backend fidelidad revisada 2026-12-27: se compara grupos de acciones/resultados/alcance inglés-español (incluye inflexiones habituales) de respuesta contra la nota. Se remueve únicamente el nombre y aliases de la habilidad seleccionada antes de comparar acciones/entidades, evitando que `Leadership` cuente como evidencia de `leading`; la validación aparte sigue exigiendo que la frase mencione la habilidad. Agregadas pruebas de acción distinta (coordinar vs explicar), equipo/departamento/cliente añadido, formas inflectadas fuera del mapa y nota española «coordiné una reunión» con «Demonstrated leadership skills by coordinating a meeting…». Verificación: Ruff limpio; sugerencias + facts API = 17 passed. Límite determinista: una forma verbal inglesa no reconocida que termina en -ed/-ing se descarta; la cobertura de verbos base en presente se limita al léxico mapeado, por lo que no prueba equivalencia semántica completa. No Docker.

### Despliegue local del 27 de diciembre

- Backend y frontend reconstruidos y recreados con `docker compose up -d --no-build --force-recreate --wait backend frontend`. Se conservó el volumen de datos. Nginx responde `status=ok` y la nueva ruta devuelve el 404 esperado para un borrador inexistente. La suma del servicio desplegado coincide con el código local y el paquete de Nginx contiene la opción de sugerencias.
- Pasaron los 5 E2E con el verificador final y 211 pruebas frontend. Ruff, formato, mypy, TypeScript y ESLint pasaron. Falta anotar el resultado de la última suite completa de backend, en curso en `/tmp/soft-skill-backend-final.log`. No queda pendiente el despliegue.
- La primera suite posterior a la reconstrucción pasó 2170 casos. Tres pruebas de salud y errores usaban create_app() con la ruta por defecto y chocaron con SQLite del servicio activo al intentar abrirlo en modo WAL. Las tres pasan con una base temporal. Se repite la suite completa con `RESUMATCH_DATA_DIR` apuntando a un directorio temporal, en `/tmp/soft-skill-backend-isolated.log`. La base del contenedor mantiene `journal_mode=delete` y `quick_check=ok`.

### Cierre

La suite completa en una base temporal terminó con 2173 aprobadas, 4 omitidas por ser pruebas de rendimiento optativas y 3 fallos esperados preexistentes. El cambio está desplegado y puede usarse en el mismo borrador. Los ensayos de IA usaron un proveedor simulado. El control de zoom de Chrome no se probó directamente y se cubrió la ventana CSS equivalente. La verificación factual usa reglas de vocabulario y la confirmación explícita de la persona.

### Recuperación del frontend tras desplegar

Una pestaña abierta antes del despliegue solicitaba `RewriteStartPage-DLsLTSCa.js`, que respondía 404. Se añadió un manejador de `vite:preloadError` que recarga la misma URL una vez por versión, con protección en sessionStorage. Se reconstruyó y recreó solo frontend. En Chrome se simuló tanto un archivo ausente de forma transitoria como uno ausente de forma persistente: la ruta se recuperó en el primer caso y el segundo mostró el error después de una sola recarga. Pasaron 211 pruebas de frontend, ESLint y TypeScript.

### Mensajes y rechazos de sugerencias

Los intentos con OpenAI devolvían HTTP 422 y la interfaz mostraba el mensaje genérico de proveedor no disponible. Los logs históricos no distinguen el motivo de validación. Se desplegaron avisos separados para consentimiento, proveedor y verificación, con registro solo del código de rechazo. El prompt pide conservar o traducir literalmente la acción y respetar el formato de guardado. Si una acción inglesa no está en el vocabulario del verificador, puede conservarse cuando aparece literalmente en la nota y el resto de la frase cumple las comprobaciones. Pasaron 17 pruebas de API, 212 de frontend y el E2E de sugerencias con proveedor simulado. Se reconstruyeron y recrearon ambos servicios y Nginx respondió correctamente.

### Reintento de sugerencias rechazadas

Los logs confirmaron que el proveedor respondió y que la comprobación del respaldo factual rechazó el resultado. Se reprodujo con una nota sintética una conjugación española válida que no se reconocía, «expliqué». El verificador ahora acepta esa forma y compara inflexiones inglesas equivalentes contra el mismo texto. Si una propuesta no queda respaldada, hay un segundo intento con el mismo contexto redactado, instrucciones más literales y el presupuesto original del proveedor. La segunda frase vuelve a pasar todas las validaciones. Los logs registran solo un código de motivo. Pasan 18 pruebas de la API de sugerencias y hechos. Falta confirmar el contenedor actualizado.
- Backend reconstruido y recreado. Nginx confirmó salud y el caso de «expliqué cambios al equipo» pasó dentro del contenedor. No se reprodujo el texto original del usuario ni se volvió a enviar al proveedor durante las pruebas.

### Caso de Communication con requisitos de negocio

La nota en español reproducía dos rechazos distintos. El vocabulario no reconocía «comunicacion» como respaldo del verbo «communicated». El validador de hechos también identifica «business requirements» como una habilidad separada. Se agregó el reconocimiento del sustantivo con y sin tilde, dejando fuera la interpretación de «negocio» como negociación. El reintento pide describir en palabras corrientes el trabajo que se interpreta como otra habilidad. La prueba con la nota facilitada y proveedor simulado verifica que la reformulación final pasa y que una negociación o reducción de costes inventadas siguen rechazándose. Pasaron 19 pruebas de API, Ruff y mypy.
- Backend desplegado. Docker reportó saludable y el proxy del frontend devolvió status=ok. La nota se verificó con respuestas simuladas, sin reenviarla a Terra.

### Redacción literal cuando las respuestas de IA se descartan

El intento real para Communication devolvió `action_or_scope` y luego `unmatched_wording`. El endpoint conserva el flujo con IA y añade una opción literal para notas de Communication en español con audiencia reconocida y un propósito opcional explícito. La segunda llamada puede usar esa frase comprobada como modelo. Si ambas propuestas se descartan, la opción literal solo se muestra después de pasar el mismo validador de guardado y de respaldo factual. Se identifica en la vista previa y sigue requiriendo confirmación. El patrón es acotado y no se aplica a notas que no comprende. Pasaron 20 pruebas focalizadas de API y 213 pruebas de frontend, incluyendo el caso con dos respuestas descartadas. Pendiente recrear y comprobar ambos servicios.
- Despliegue terminado. Salud del backend y proxy confirmadas. Se verificó el resultado de respaldo contra el borrador del incidente con SQLite en modo lectura y dos respuestas simuladas descartadas. La comprobación no modificó el borrador ni envió la nota al proveedor.

### Seguimiento pendiente

Una sugerencia respondió 200 y varios guardados posteriores devolvieron 422. Se preparó un [spec de contexto del CV y verificación de guardado](soft-skill-context-and-save-verification-spec.md) para una implementación posterior con Luna. Distingue el contexto de la experiencia seleccionada de la nueva evidencia declarada en la nota y exige comprobar el efecto sobre el borrador antes de mostrar la sugerencia. Este seguimiento queda en fase de diseño.
