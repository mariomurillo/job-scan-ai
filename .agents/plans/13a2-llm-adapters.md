# Plan 13a2. Proveedores LLM: adaptadores, presets y Azure OpenAI

## Objetivo
Implementar los adaptadores que usa el registro de 13a: cuatro nativos (`ollama`, `gemini`, `anthropic`, `openai`), uno genérico OpenAI-compatible que sirve a seis entradas del registro, y uno dedicado para Azure OpenAI.

## Prerrequisitos
13a (registro, `post_json`, `parse_skills`, errores). Mismo agente que 13a o inmediatamente después.

## Archivos
```
backend/app/llm/
├── ollama.py (reescribir)  gemini.py  anthropic.py  openai.py
├── openai_compat.py     # OpenAICompatExtractor: presets y openai_compatible
├── azure_openai.py      # AzureOpenAIExtractor
backend/tests/llm/test_llm_adapters.py  test_llm_presets.py  test_llm_azure.py
```

## Contrato común
`__init__(info: ProviderInfo, model, base_url, api_key: str | None, extra: dict[str, str])`, `name = info.id`, `extract(job_text, timeout_s)` → arma el cuerpo, llama a `post_json`, extrae el texto y devuelve `parse_skills(texto)`. La clave nunca va en la URL. El modelo se valida con `^[A-Za-z0-9._:/@-]{1,100}$` antes de usarlo.

## Adaptadores nativos
| Proveedor | POST | Autenticación | Salida JSON | Texto en |
|---|---|---|---|---|
| ollama | `/api/chat`, `stream:false` | ninguna | `format=SKILLS_SCHEMA` | `message.content` |
| gemini | `/v1beta/models/{model}:generateContent` | `x-goog-api-key` | `generationConfig.responseMimeType="application/json"` + esquema | `candidates[0].content.parts[*].text` |
| anthropic | `/v1/messages` | `x-api-key`, `anthropic-version: 2023-06-01` | `output_config.format={type:"json_schema",schema}`; `max_tokens` | primer bloque `type=="text"`; exigir `stop_reason=="end_turn"` |
| openai | `{base}/chat/completions` | `Authorization: Bearer` | `response_format={type:"json_schema",json_schema:{name:"skills",strict:true,schema}}`; `max_completion_tokens` | `choices[0].message.content`; `refusal` no nulo → `invalid_response` |

Notas:
- **anthropic**: `claude-haiku-5-5` piensa por defecto (esfuerzo `medium`) y el pensamiento consume `max_tokens`. Enviar `output_config.effort="low"` y `max_tokens=4096` (excepción a `MAX_OUTPUT_TOKENS`). No enviar `temperature`/`top_p`. `stop_reason` `refusal` o `max_tokens` → `invalid_response`. Ignorar bloques `thinking`.
- **gemini**: Gemini admite `?key=`; prohibido usarlo. El nombre del campo de esquema (`responseJsonSchema` o `responseSchema`) va en una constante: no se pudo confirmar (ver Verificación).

## Adaptador OpenAI-compatible (`openai_compat.py`)
`POST {base_url}/chat/completions`, `Authorization: Bearer <key>` (se omite la cabecera si no hay clave y `needs_key == "optional"`). Texto en `choices[0].message.content`. El modo de salida lo fija `info.json_mode`:
- `schema`: `response_format={type:"json_schema",json_schema:{name:"skills",strict:true,schema}}`.
- `object`: `response_format={type:"json_object"}`.

| id | json_mode | Tokens máx. | Particularidades |
|---|---|---|---|
| `openrouter` | schema | `max_tokens` | Añadir `provider: {require_parameters: true}` al cuerpo para enrutar solo a endpoints que soporten la salida estructurada. Modelo con prefijo de proveedor (`vendor/model`); sin valor por defecto: el usuario lo elige. Cabeceras `HTTP-Referer`/`X-Title` no se envían |
| `mistral` | schema | `max_tokens` | Admite `text`, `json_object`, `json_schema` |
| `groq` | schema | `max_completion_tokens` | `strict:true` solo en algunos modelos (el de por defecto lo soporta). Si el usuario elige otro, un 400 se muestra como `bad_request` con ayuda "this model may not support structured output" |
| `deepseek` | object | `max_tokens` | Solo `json_object`; el prompt debe contener "json". Puede devolver `content` vacío con `finish_reason="stop"` → `invalid_response`. Ruta `/chat/completions` directamente sobre el host |
| `xai` | schema | `max_tokens` | Ver Verificación |
| `openai_compatible` | object | `max_tokens` | URL y modelo libres; clave opcional (LM Studio, vLLM, llama.cpp) |

## Azure OpenAI (`azure_openai.py`)
Ajustes no secretos (13b): `base_url` = endpoint del recurso (`https://<recurso>.openai.azure.com` o `https://<recurso>.services.ai.azure.com`), `model` = **nombre del deployment**, `api_version` (campo extra, por defecto vacío).
- Autenticación: cabecera `api-key: <key>` (no `Authorization`). Entra ID no se soporta.
- `api_version` vacío (por defecto) → API v1: `POST {base_url}/openai/v1/chat/completions`, deployment en `model` del cuerpo, sin query.
- `api_version` con valor (`^\d{4}-\d{2}-\d{2}(-preview)?$`) → ruta clásica: `POST {base_url}/openai/deployments/{deployment}/chat/completions?api-version={v}`. Es la única query permitida en todo el sistema y la construye el adaptador, no el usuario.
- Cuerpo como `openai` (`json_schema` estricto, `max_completion_tokens`). Un 400 por filtro de contenido → `bad_request`.
- SSRF: `guard_url` exige `https` y que el host termine en `.openai.azure.com`, `.services.ai.azure.com` o `.cognitiveservices.azure.com` (lista fija en 13c), además de las reglas generales.

## Verificación (documentación oficial consultada el 2026-12-21)
| id | Verificado | Pendiente para el implementador |
|---|---|---|
| gemini | host, `x-goog-api-key`, `gemini-3.5-flash-lite` estable | La guía actual de salida estructurada documenta la Interactions API (`/v1beta/interactions`, `response_format`); confirmar que `generateContent` sigue vigente y el nombre del campo de esquema. Si no, migrar el adaptador |
| anthropic | endpoint, cabeceras, `output_config.format`, `claude-haiku-5-5` | Existe versión de API `2026-10-21`; se fija `2023-06-01` a propósito |
| openai | `gpt-6-luna` como modelo más barato | Parámetros de chat completions no releídos |
| openrouter | URL, Bearer, `json_schema`, `require_parameters` | Ninguno |
| mistral | ruta `/v1/chat/completions`, `response_format`, `max_tokens` | Host `api.mistral.ai` y validez de `mistral-small-latest` (confirmar con `GET /v1/models`) |
| groq | URL, Bearer, modelo de producción con `strict` | Nombre del parámetro de tokens |
| deepseek | URL, ruta, Bearer, `json_object`, `deepseek-flash` | Ninguno |
| xai | modelos y precios | Host: la documentación redirige a `docs.grok.com` y usa `https://api.grok.com/v1`; confirmar frente a `api.x.ai`. Solo se documenta `json_schema` en la Responses API: confirmar en chat completions o bajar a `object`. Modelo por defecto elegido por precio, no confirmado como el más rápido |
| azure_openai | cabecera `api-key`, ruta v1 y ruta clásica, sufijos de host | Que `api-key` funcione en `/openai/v1/chat/completions` (el ejemplo REST de chat usa Bearer); última `api-version` GA |
| ollama | sin cambios respecto al plan 11 | `format` con esquema requiere Ollama ≥ 0.5 |

## Criterios de aceptación
1. Cada adaptador envía la URL, cabeceras y cuerpo de las tablas (comprobado con `post_json` falso).
2. Añadir un preset nuevo es una entrada en `registry.py`, sin código nuevo.
3. Ningún adaptador pone la clave en la URL ni en un mensaje de error.

## Casos de prueba
- Por adaptador: respuesta válida; 401; 429; timeout.
- `anthropic`: bloque `thinking` antes del `text` → se usa el `text`; `stop_reason="max_tokens"` y `"refusal"` → error.
- `openai`: `refusal` presente → error.
- Presets (parametrizado sobre el registro): URL final y cabecera correctas; `openrouter` incluye `require_parameters`; `deepseek` usa `json_object` y contenido en blanco → error; `openai_compatible` sin clave → sin `Authorization`.
- Azure: `api_version` vacío → ruta v1; con valor → ruta clásica con query; `api_version="x&y=1"` → `ValueError`; cabecera `api-key` y ninguna `Authorization`.
