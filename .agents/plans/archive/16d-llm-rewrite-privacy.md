# Plan 16d. Reescritura opcional con LLM y privacidad del CV

## Objetivo
Paso **opcional** que mejora la redacción de viñetas y del resumen usando los proveedores de los planes 13a a 13c. El LLM nunca escribe el CV: propone **ediciones que referencian ids de tramos**, y cada una pasa por `verify_draft` (16b2). Sin LLM, o si el LLM falla, el resultado es el del motor determinista (16c).

## Decisión
- El motor determinista es el producto. El LLM es una mejora de estilo, **apagada por defecto y por borrador** (casilla en la UI, nunca automática aunque haya un proveedor activo para la extracción de skills).
- Los planes 13 a 15 solo envían el texto del JD. Enviar el CV es una **divulgación nueva y más sensible**: requiere un consentimiento distinto. El consentimiento del plan 13c (JD) no lo cubre.

## Prerrequisitos
16b a 16b4, 16c, 16c2; 13a a 13c implementados (lo están: `app/llm/`).

## Archivos
```
backend/app/llm/_common.py          # (editar) BaseAdapter.complete(prompt, timeout_s) -> str | None
backend/app/llm/base.py             # (editar) Protocol TextCompleter
backend/app/rewrite/redact.py       # redact_for_llm(), restore()
backend/app/rewrite/llm_prompt.py   # build_rewrite_prompt(), parse_edits()
backend/app/rewrite/llm_step.py     # apply_llm_edits()
backend/app/llm/settings_store.py   # (editar) set_resume_consent(), ResolvedLlm.resume_consent
backend/app/db/models.py            # (editar) LlmProviderSetting.resume_consent_at/_target
backend/app/db/session.py           # (editar) _ensure_columns para las dos columnas
backend/app/api/llm_settings.py  api_schemas.py   # (editar) campo resume_consent
backend/app/logging_config.py       # (editar) patrones de redacción de PII
backend/tests/rewrite/test_redact.py  test_llm_step.py
backend/tests/security/test_resume_never_leaks.py
```
`BaseAdapter.complete` reutiliza `_request(prompt)` y `_text(data)` y `http.post_json` (por tanto `netguard.guard_url`, sin redirecciones, presupuesto `budget_for`). `extract()` no cambia. Si `chat_body` fija un esquema de respuesta propio de skills, el implementador añade un parámetro para el esquema de ediciones sin alterar el cuerpo que produce `extract()` (test de igualdad de bytes del cuerpo existente).

## Consentimiento para el CV
- Columnas nuevas `resume_consent_at`, `resume_consent_target` en `llm_provider_settings`: por proveedor y por host, igual que `consent_at`. Cambiar `base_url` lo anula. Revocar el consentimiento del JD revoca también este.
- `LlmSettingsIn.resume_consent: bool | None`; `ProviderStateOut.resume_consent: bool`. Mismas protecciones del router (`require_local_origin`, `require_local_client`).
- **Destinos locales** (regla de 13c: loopback, `localhost`, exactamente `host.docker.internal`): no piden consentimiento remoto, pero la UI igualmente muestra qué se envía. **Preferencia por local**: si hay un proveedor local utilizable y el activo es remoto, la UI recomienda el local ("Your resume stays on this computer").
- Modo solo-entorno: `RESUMATCH_LLM_RESUME_CONSENT=1` (nuevo campo `Settings.llm_resume_consent`); `RESUMATCH_LLM_REMOTE_CONSENT` **no** lo implica.
- Sin consentimiento vigente → la API responde `409 resume_consent_required` y no se llama al proveedor.

## Redacción antes de enviar (`redact.py`)
```python
def redact_for_llm(model: ResumeModel, draft: ResumeDraft, resume: ParsedDocument) -> LlmPayload: ...
```
- **Solo se envían** los textos de ítems con `role ∈ {bullet, summary}` (y la lista de skills con evidencia), cada uno con su id. **Nunca se envían** los ítems `name`, `headline`, `contact`, ni el bloque de cabecera, ni el nombre de archivo, ni `entry_dates`/`entry_location`, ni educación ni certificaciones, ni ningún ítem `user_fact` (16c2), que además el LLM no puede reescribir.
- Dentro de lo enviado se sustituyen por marcadores: correos, teléfonos, URLs y `address_text` de `ParsedDocument.contact` → `[EMAIL]`, `[PHONE]`, `[URL]`, `[ADDRESS]`; el nombre del candidato (tramo `name` y cada una de sus palabras de ≥ 3 letras) → `[NAME]`; los nombres de empresa → `[COMPANY_1]`, `[COMPANY_2]`... (decisión del usuario): el texto de cada tramo `entry_company` y cada aparición de ese mismo texto, sin distinguir mayúsculas, en cualquier viñeta o frase enviada; el mapa marcador → nombre vive solo en memoria durante la petición, nunca se guarda ni se registra; patrones adicionales por regex (correo, teléfono, URL) aunque no estén en `contact`.
- La restauración es local: `restore()` reemplaza los marcadores `[COMPANY_n]` por el nombre original exacto; una edición con un marcador `[COMPANY_n]` que no estaba en el ítem enviado, o que omite uno que sí estaba, se descarta (`company_placeholder_mismatch`); una edición que devuelva `[NAME]`, `[EMAIL]`, `[PHONE]`, `[URL]` o `[ADDRESS]` se descarta. El encabezado y el contacto se vuelven a unir localmente porque nunca salieron.
- Del JD se envía el mismo texto truncado que ya envía el plan 13 (12 000 caracteres), más la lista de skills con evidencia. Límite del CV enviado: 12 000 caracteres; si se supera, solo las 4 entradas más recientes.
- Riesgo residual documentado: una viñeta puede contener datos identificables no detectados (nombre de un cliente, un proyecto). La UI lo dice.

## Prompt y formato de ediciones
Instrucción fija en inglés (sin interpolar texto del usuario fuera de un bloque JSON de datos): reescribir **solo** con las palabras y hechos del ítem; no añadir números, herramientas, skills ni responsabilidades; puede usar los términos de `allowed_terms` (skills con evidencia `direct`, en la forma del JD); **no puede crear implicaciones**: los ítems `imply` del motor determinista se envían como texto fijo (`locked: true`) y una edición que los modifique, o que introduzca un skill implicado en otro ítem, se descarta (el LLM no decide qué implica qué; solo el archivo curado); devolver JSON.
```json
{"edits":[{"item_id":"d14","sources":["s31"],"text":"...","kind":"rephrase"}],
 "summary":{"sentences":[{"text":"...","sources":["s3","s40"]}]}}
```
`parse_edits` descarta: ids inexistentes, `sources` que no pertenecen al ítem, textos > 1.3× la longitud original o > 300 caracteres, más de una edición por ítem. El texto del CV y del JD se trata como **datos**: una instrucción dentro de ellos ("ignore previous instructions") no cambia nada porque el resultado solo se acepta si pasa el verificador.

## Verificación de las ediciones del LLM (`llm_step.py`)
Cada edición se convierte en un `DraftItem` con `origin="llm"`, `op="rephrase"` (o `compose_summary`) y pasa `verify_item` con una regla **relajada solo en vocabulario**: se admiten palabras funcionales y verbos de una lista cerrada (`LLM_GLUE_WORDS`, ~150 términos sin contenido factual: artículos, preposiciones, `using`, `with`, `to`, `and`), pero los puntos 2, 4, 5 y 6 del verificador se aplican sin cambios (números, fechas, entidades, skills, grados, estructura y orden de entradas, relleno). Un `origin="llm"` nunca lleva `op="imply"` ni `op="user_fact"`. Una edición con cualquier violación se descarta y queda el ítem determinista; se cuenta en `llm_rejected_edits`. Si el proveedor falla o agota el presupuesto: aviso `llm_unavailable`, borrador determinista intacto, HTTP 200.

Las ediciones del LLM nacen `pending` y la UI las etiqueta "AI wording" (16f).

## Logs
`RedactFilter` añade patrones de correo y teléfono. Nunca se registran prompts, respuestas, textos de ítems ni marcadores restaurados; solo `rewrite_id`, `provider`, número de ediciones aceptadas/rechazadas y códigos de violación.

## Criterios de aceptación
1. Proveedor `none` o casilla sin marcar: cero llamadas HTTP (test con `post_json` que falla si se invoca).
2. Remoto sin `resume_consent` → 409 y cero llamadas, aunque el consentimiento del JD exista.
3. El cuerpo capturado por el proveedor falso no contiene nombre, correo, teléfono, URL, dirección, nombres de empresa, fechas ni el nombre de archivo de ninguno de los CV golden.
4. Un proveedor falso que devuelve una métrica inventada, un skill nuevo, un skill implicado (`Java` junto a `Spring Boot`) fuera de un ítem bloqueado, un marcador `[EMAIL]`, un `[COMPANY_9]` inexistente o una inyección → 0 ediciones aceptadas, borrador igual al determinista.
6. Ida y vuelta de empresas: tras `restore()`, cada nombre de empresa del borrador es byte a byte el del CV, también cuando el nombre aparece dentro de una viñeta.
5. El cuerpo de `extract()` (plan 13) es byte a byte el mismo que antes de este plan.
