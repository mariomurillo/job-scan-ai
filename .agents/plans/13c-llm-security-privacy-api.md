# Plan 13c. API de ajustes LLM, privacidad y seguridad

## Objetivo
Exponer por HTTP los ajustes **no secretos** del LLM y el estado de las claves (configurada o no), con consentimiento explícito para destinos remotos, protección SSRF, comprobación de origen y redacción de secretos. Ningún endpoint recibe ni devuelve claves.

## Prerrequisitos
13a, 13a2 y 13b.

## Archivos
```
backend/app/api/llm_settings.py     # router /settings/llm
backend/app/api/__init__.py         # (editar) incluir router
backend/app/api_schemas.py          # (editar) modelos de abajo
backend/app/llm/netguard.py         # guard_url(), is_local_host()
backend/app/security.py             # require_local_origin, RateLimiter
backend/app/logging_config.py       # (editar) RedactFilter
backend/app/errors.py               # (editar) no devolver `input` en 422
backend/tests/api/test_llm_settings_api.py
backend/tests/security/test_netguard.py  test_origin.py  test_redaction.py
```

## Endpoints (prefijo `/api/v1/settings/llm`)
| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `GET /providers` | | `200 {"items":[ProviderInfoOut]}` (metadatos del registro, incluido `key_env`) |
| `GET ` | | `200 LlmSettingsOut` |
| `PUT ` | `LlmSettingsIn` | `200 LlmSettingsOut` |
| `POST /test` | `{"provider":"gemini"}` | `200 {"ok":true,"latency_ms":412,"model":"..."}` o `{"ok":false,"code":"auth_failed","message":"..."}` |

```json
// LlmSettingsOut
{"provider":"gemini","settings_ui_enabled":true,"bound_local":true,
 "providers":[{"id":"gemini","model":"gemini-3.5-flash-lite","base_url":"https://...",
   "extra":{},"is_remote":true,"consent":true,
   "needs_key":"required","key_env":"RESUMATCH_GEMINI_API_KEY",
   "key_configured":true,"key_hint":"…9f2a",
   "locked_fields":[],"usable":true,"reason":null}]}
// LlmSettingsIn (todos opcionales; `target` = proveedor al que aplican model/base_url/extra/consent)
{"provider":"gemini","target":"gemini","model":"...","base_url":"...","extra":{"api_version":""},"consent":true}
```
- **No existe ningún endpoint que acepte una clave.** `LlmSettingsIn` usa `extra="forbid"`: un cuerpo con `api_key` → 422 (y el manejador no devuelve el valor recibido).
- `key_configured` y `key_hint` salen de `KeyStore` (13b). `key_hint` es `null` si la clave es corta. `key_env` es un nombre de variable, no un secreto.
- `locked_fields`: campos fijados por `RESUMATCH_LLM_PROVIDER/_MODEL/_URL`.
- `PUT` que activa un proveedor: remoto sin `consent` vigente → `409 consent_required`; `needs_key=="required"` sin clave en el entorno → `409 key_missing` (el mensaje nombra la variable). Guardar modelo/URL de un proveedor **sin activarlo** se permite aunque falte la clave. Campo bloqueado → `409 locked_by_env`. Proveedor desconocido → `404`. URL bloqueada → `422 blocked_url` en `base_url`. `RESUMATCH_LLM_SETTINGS_UI=0` → `403 settings_ui_disabled` en `PUT` y `/test`.
- `POST /test` usa los ajustes **guardados** y la clave del entorno (nunca recibe clave ni URL en el cuerpo, para no servir de oráculo SSRF) y envía un JD fijo incluido en el código. Límite: 5 llamadas por minuto por proceso → `429 rate_limited`.
- `GET /meta` añade `llm: {"provider":"...","label":"...","is_remote":bool,"usable":bool}` para los avisos de la página de escaneo (14a).

## Privacidad
- Solo se envía el texto del JD truncado. Nunca el CV, datos de contacto, nombre de archivo ni `job_title`/`company`. Los adaptadores solo reciben `job_text`: se impone por firma.
- **Destino local** = host loopback (`127.0.0.0/8`, `::1`, `localhost`) **o exactamente `host.docker.internal`** (comparación de cadena completa, sin distinguir mayúsculas; ni sufijos ni `*.docker.internal`). Decisión cerrada: desde un contenedor ese nombre es la propia máquina del usuario, así que no pide consentimiento remoto y usa el presupuesto de 8 s. Todo lo demás es remoto, incluidas las IP privadas RFC 1918 (otra máquina de la LAN).
- `is_remote`: `locality` del registro; para `by_host` (`ollama`, `openai_compatible`) lo decide la regla anterior sobre `base_url`.
- Riesgo residual documentado: se confía en la resolución de nombres del contenedor para `host.docker.internal`.
- El consentimiento es por proveedor y por host, con fecha. Revocarlo (`consent:false`) desactiva el proveedor si era el activo (`provider` vuelve a `none`).
- Esta regla sustituye a la comprobación de `OllamaExtractor.__init__` del plan 11.

## netguard.guard_url(url, provider)
1. Esquema `https`. `http` solo si el destino es local, o si el proveedor es `ollama`/`openai_compatible` y el host es una IP privada RFC 1918.
2. Sin usuario ni contraseña, sin fragmento ni query; longitud ≤ 300.
3. `azure_openai`: `https` y host terminado en `.openai.azure.com`, `.services.ai.azure.com` o `.cognitiveservices.azure.com`.
4. Proveedores con URL no editable: el host debe ser el del registro.
5. Resolver con `socket.getaddrinfo` y rechazar si **alguna** dirección es link-local (`169.254.0.0/16`, incluye `169.254.169.254`; `fe80::/10`), multicast, no especificada, reservada, o IPv4 mapeada en IPv6 hacia esos rangos. `metadata.google.internal` y similares se rechazan por nombre. Para `host.docker.internal` se omite la exigencia de dirección pública pero no el rechazo de link-local.
6. Redirecciones desactivadas (13a). La comprobación se repite en cada llamada. Riesgo residual aceptado: DNS rebinding entre resolución y conexión.

## Origen, Host y cliente no local
`require_local_origin` (dependencia de todo el router):
- `Host` debe ser `localhost`, `127.0.0.1` o `[::1]` (cualquier puerto), `backend` (nginx de compose) o estar en `RESUMATCH_ALLOWED_HOSTS`. Si no → `403 forbidden_host`.
- En `PUT` y `POST`: si hay `Origin`, debe estar en `cors_origins` o coincidir con el `Host`; `Sec-Fetch-Site: cross-site` → `403 forbidden_origin`. Se exige `Content-Type: application/json`.
- `PUT` y `/test` responden `403 non_local_client` si `request.client.host` no es loopback ni red privada de Docker, salvo `RESUMATCH_ALLOW_REMOTE_SETTINGS=1`. `bound_local` lo refleja. La app sigue sin autenticación: no debe publicarse en red.

## Redacción
- `RedactFilter` en el logger raíz: sustituye por `[REDACTED]` cada valor de `KeyStore.all_values()` y los patrones `sk-[A-Za-z0-9_-]{16,}`, `AIza[0-9A-Za-z_-]{20,}`, `gsk_[A-Za-z0-9]{20,}`, `xai-[A-Za-z0-9]{20,}`, `Bearer \S+`, `(x-api-key|api-key|x-goog-api-key): \S+`.
- El aviso de fallo en `scan_service` deja de usar `exc_info=True` para `ProviderError` y registra solo `provider` y `code`.
- `_validation_handler` ya no incluye el valor recibido.
- `report_json` y `warnings` solo llevan `llm:<provider>`, `llm_unavailable` o `llm_not_configured`.

## Criterios de aceptación
1. Ninguna respuesta contiene una clave del entorno (test que recorre todos los endpoints).
2. Activar un remoto sin consentimiento → 409 sin cambios; sin clave → `409 key_missing`.
3. Todas las URL de la lista SSRF se rechazan al guardar y al llamar.
4. `Origin: https://evil.example` → 403; `Host: evil.example` → 403.
5. La sexta llamada a `/test` en un minuto → 429.
6. Los logs capturados al guardar, probar y escanear no contienen la clave.

## Casos de prueba
- CRUD de ajustes; `key_configured` true/false según el `KeyStore` inyectado; cuerpo con `api_key` → 422 sin eco del valor.
- Env define proveedor → `locked_fields`, `PUT` → 409.
- Local: `http://host.docker.internal:11434` → `is_remote:false`, sin consentimiento. No local: `host.docker.internal.evil.com`, `x.docker.internal`, `gateway.docker.internal`, `192.168.1.10` → remoto.
- SSRF: `http://169.254.169.254/`, `http://[fe80::1]/`, `https://user:pw@host/`, `ftp://x`, `http://example.com`, nombre que resuelve a link-local (con `getaddrinfo` parcheado), Azure con `https://evil.example` → bloqueado.
- `/test` con `post_json` falso: éxito; 401 → `auth_failed` sin cuerpo del proveedor.
- Escaneo con proveedor que falla → 201, `llm_unavailable`, clave ausente de `report_json`.
