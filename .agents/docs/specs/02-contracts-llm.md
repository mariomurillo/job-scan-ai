---
status: accepted
updated: 2026-12-27
scope: contracts-llm
---

# Contratos LLM Opcionales — `/api/v1/llm`

Fuente de verdad sincronizada con `backend/app/api_schemas.py` y `backend/app/api/llm_settings.py`.

## Invariantes de arquitectura

- **Apagado por defecto:** `provider = "none"`.
- **Resolución de configuración (precedencia):** `env` (`RESUMATCH_LLM_PROVIDER`, `RESUMATCH_LLM_MODEL`, `RESUMATCH_LLM_URL`) > **DB** > **default**.
- **Secretos solo por entorno:** claves API únicamente en `RESUMATCH_<PROVIDER>_API_KEY`. La API HTTP nunca acepta ni devuelve claves (`LlmSettingsIn` usa `extra="forbid"`).
- **Local vs remoto:** `ollama` y `host.docker.internal` cuentan como locales.
- **Seguridad de red:** guarda SSRF en `netguard.py`; punto único de salida HTTP en `backend/app/llm/http.py`.
- **Doble consentimiento por proveedor+host:**
  - `consent`: autoriza enviar texto de la JD.
  - `resume_consent`: autoriza enviar texto del CV (rewrite).
  - Cambiar `base_url` / host revoca el consentimiento existente.
- **Presupuestos y degradación:**
  - Timeout: `20 s` remoto / `8 s` local.
  - JD truncada a `12,000` chars.
  - `MAX_OUTPUT_TOKENS = 8192`.
  - Los fallos del LLM nunca rompen el escaneo: emiten `llm_unavailable` o `llm_not_configured`.
- **Regla de fusión (`merge_llm_skills`):** las skills devueltas por el LLM no se confían a ciegas; se validan contra la taxonomía/texto y se limitan a `MAX_ADDED = 30`.

## Rutas HTTP (`/api/v1/llm`)

| Método y ruta | Entrada | Salida |
|---|---|---|
| `GET /providers` | — | `ProviderList` (`items: list[ProviderInfoOut]`) |
| `GET /providers/{provider_id}/models` | — | `ProviderModelsOut` (`source`: `curated \| live \| curated_fallback`, `models: list[ModelOptionOut]`) |
| `GET /settings` | — | `LlmSettingsOut` (`provider`, `bound_local`, `providers: list[ProviderStateOut]`) |
| `PATCH /settings` | `LlmSettingsIn` | `LlmSettingsOut` |
| `POST /test` | `LlmTestIn` | `LlmTestOut` |

## Esquemas HTTP (`api_schemas.py`)

### `ProviderInfoOut`
- Descriptor estático del proveedor: `id`, nombre visible, tipo local/remoto, requerimientos de env var/URL base y capacidades.

### `ModelOptionOut`
- Opción de modelo seleccionable: identificador de modelo y metadatos de etiqueta/origen.

### `ProviderModelsOut`
- `source: Literal["curated", "live", "curated_fallback"]`
- `models: list[ModelOptionOut]`

### `ProviderStateOut`
- Estado efectivo por proveedor: selección activa, modelo, `base_url`, disponibilidad de clave en env (booleano, nunca el valor), origen de overrides (`env`/`db`), `consent` y `resume_consent`.

### `LlmSettingsOut`
- `provider: str` (`"none"` cuando está desactivado)
- `bound_local: bool`
- `providers: list[ProviderStateOut]`

### `LlmSettingsIn` (`extra="forbid"`)
- Actualización parcial de proveedor activo, modelo, `base_url`, `consent` y `resume_consent`. Rechaza campos desconocidos (incluidas claves API).

### `LlmTestIn` / `LlmTestOut`
- `LlmTestIn`: parámetros objetivo para prueba de conectividad del proveedor/modelo.
- `LlmTestOut`:
  - `ok: bool`
  - `latency_ms: int | None`
  - `model: str | None`
  - `code: str | None`
  - `message: str | None`

### `LlmMetaOut` (incluido opcionalmente en `MetaOut` de `GET /api/v1/meta`)
- Resumen público del estado LLM activo (sin exponer secretos) para inicializar la UI.

## Operación y depuración

Ver guía de diagnóstico en [../../runbooks/llm-debug.md](../../runbooks/llm-debug.md).
