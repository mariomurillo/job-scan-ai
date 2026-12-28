---
status: archived
archived_at: 2026-12-27
---

# Technical Specification: Dropdown Model Selection for OpenRouter, OpenAI, and Gemini (plus AGY / Compatible Gateways)

- **Document Path:** `docs/specs/settings-model-dropdown-spec.md`
- **Status:** Draft — Pending Approval
- **Scope:** `backend/app/llm/{model_catalog,registry,http}.py`, `backend/app/api/llm_settings.py`, `backend/app/api_schemas.py`, `frontend/src/api/{settings,hooks,types}.ts`, `frontend/src/features/settings/{ModelSelect,ProviderForm}.tsx`, `frontend/src/strings.ts`, and backend/frontend tests.

---

## 1. Problem Statement & Motivation

In [ProviderForm.tsx](file:///Users/mario.murillo/Git/job-scan-ai/frontend/src/features/settings/ProviderForm.tsx), the **Model** field is currently a raw `<input>` text box for every provider:
- **OpenRouter** has `default_model = None` and requires exact vendor-prefixed slugs (e.g., `google/gemini-2.5-flash`, `openai/gpt-4.1-mini`, `anthropic/claude-sonnet-4.5`). Any typo produces a cryptic HTTP 400 `"provider rejected the request"` at scan/rewrite time (documented in `context.md` Lesson #2).
- **OpenAI** and **Gemini** (and Antigravity/AGY-routed Gemini or OpenAI-compatible gateways) require exact API model identifiers that change frequently; typing them manually leads to typos, selecting non-chat/embedding models, or picking heavy reasoning models that exhaust output budgets.

**Goal:** Replace free-text model entry with curated + optionally refreshable **dropdown / searchable combobox selectors** for **`openrouter`**, **`openai`**, and **`gemini`** (and cleanly extensible to `anthropic`, `ollama`, and `openai_compatible` / AGY gateways), while keeping a validated *"Custom model ID"* fallback so newly released models are never blocked.

---

## 2. Design Principles & Privacy Invariants

1. **Zero Unsolicited Network Calls (Local-First Default):**
   - Loading `/settings` MUST **never** trigger outbound network calls automatically.
   - The dropdown opens immediately using a **curated, built-in backend catalog** (`model_catalog.py`).
   - Fetching live model lists from the provider API happens **only** when the user clicks an explicit **"Refresh models"** button (and respects `netguard.guard_url` + rate limiting).
2. **No API Keys Exposed to Frontend:** Live catalog fetches execute strictly on the backend using `KeyStore` (env vars only), never from the browser.
3. **Backward Compatibility & Escape Hatch:**
   - Any already-saved `state.model` not in the curated list stays selectable and clearly displayed (never silently overwritten).
   - An explicit **"Custom model ID..."** option lets power users enter any valid `MODEL_RE` slug (e.g., a freshly released model or an AGY/local gateway alias).
4. **Honest Default Models in `registry.py`:** Replace outdated/placeholder defaults (e.g., `gpt-6-luna`, `gemini-3.5-flash-lite`) with real, current, low-cost JSON-schema-capable production IDs (and give `openrouter` a sensible recommended default or top-listed curated options).

---

## 3. Proposed Backend Design

### 3.1 Static Curated Catalog (`backend/app/llm/model_catalog.py` [NEW])

Define a structured `ModelOption` schema:

```python
class ModelOption(BaseModel):
    id: str                                         # Exact API model ID
    label: str                                      # Human-readable name
    tier: Literal["fast", "balanced", "quality"]    # Cost/speed hint
    recommended: bool = False                       # Highlighted for scan + rewrite
    supports_json_schema: bool = True               # Strict structured outputs
    is_reasoning: bool = False                      # Warns about reasoning token overhead
    context_length: int | None = None
```

Curated built-in catalogs (verified against current provider APIs before implementation):
- **`gemini`** (Google Gemini / Gemini API):
  - `gemini-2.5-flash` (`fast`, `recommended=True`, default)
  - `gemini-2.5-flash-lite` (`fast`, `recommended=True`)
  - `gemini-2.5-pro` (`quality`, `is_reasoning=True`)
  - `gemini-2.0-flash` (`fast`)
- **`openai`** (OpenAI):
  - `gpt-4.1-mini` (`fast`, `recommended=True`, default)
  - `gpt-4.1-nano` (`fast`, `recommended=True`)
  - `gpt-4.1` (`balanced`)
  - `gpt-4o-mini` (`fast`)
  - `gpt-4o` (`balanced`)
  - `o4-mini` (`quality`, `is_reasoning=True`)
- **`openrouter`** (OpenRouter — curated starter list + live refresh from `/api/v1/models`):
  - `google/gemini-2.5-flash` (`fast`, `recommended=True`)
  - `google/gemini-2.5-flash-lite` (`fast`, `recommended=True`)
  - `openai/gpt-4.1-mini` (`fast`, `recommended=True`)
  - `anthropic/claude-sonnet-4.5` (`quality`)
  - `anthropic/claude-haiku-4.5` (`fast`, `recommended=True`)
  - `meta-llama/llama-3.3-70b-instruct` (`balanced`)
  - `deepseek/deepseek-chat-v3-0324` (`fast`)
- **`openai_compatible` / AGY Gateway & `ollama`:**
  - If `openai_compatible` points to a local/custom OpenAI-compatible gateway (such as an AGY/local proxy) or `ollama` is selected, **"Refresh models"** queries `GET {base_url}/models` (OpenAI-compat) or `GET {base_url}/api/tags` (Ollama) so models exposed by that gateway appear directly in the dropdown!
- Also include small curated lists for `anthropic` (`claude-haiku-4-5`, `claude-sonnet-4-5`) so the UI pattern is uniform.

### 3.2 Live Catalog Fetch + TTL Cache (`backend/app/llm/model_catalog.py`)

Add `fetch_live_models(provider_id, resolved) -> list[ModelOption]`:
- **OpenRouter:** `GET {base_url}/models` (public endpoint; sends `Authorization: Bearer` if key configured, works even before key is set!). Filters out image/audio/embedding-only models; extracts `id`, `name`, `context_length`, and `supports_json_schema = "structured_outputs" in supported_parameters`.
- **OpenAI / `openai_compatible`:** `GET {base_url}/models` with Bearer key (requires key for OpenAI). Filters to chat-capable prefixes (`gpt-`, `o1`, `o3`, `o4`, `chatgpt-` for OpenAI; all non-embedding IDs for `openai_compatible`).
- **Gemini:** `GET {base_url}/v1beta/models` with `x-goog-api-key` header (never `?key=`). Filters to models where `"generateContent" in supportedGenerationMethods` and strips the leading `"models/"` prefix.
- **Ollama:** `GET {base_url}/api/tags` (local). Maps installed `models[].name` directly.
- **SSRF & Timeout Guard:** Reuses `http.get_json(...)` (new small helper alongside `http.post_json` sharing the exact `guard_url` + redirect-blocking + no-secret-logging invariants) with a `10 s` timeout.
- **In-memory TTL Cache:** `15 minutes` keyed by `(provider_id, base_url, key_configured)`, max 32 entries. On live fetch failure, returns the curated catalog + `source="curated_fallback"` and a non-fatal warning message (never 500).

### 3.3 Backend API Contract (`backend/app/api/llm_settings.py` & `api_schemas.py`)

Add endpoint (local-origin + local-client + rate-limited when `refresh=true`):

```http
GET /api/v1/settings/llm/providers/{provider_id}/models?refresh=false
```

Response (`ProviderModelsOut`):
```json
{
  "provider": "openrouter",
  "source": "curated",
  "supports_refresh": true,
  "warning": null,
  "models": [
    {
      "id": "google/gemini-2.5-flash",
      "label": "Google: Gemini 2.5 Flash",
      "tier": "fast",
      "recommended": true,
      "supports_json_schema": true,
      "is_reasoning": false,
      "context_length": 1048576
    }
  ]
}
```

- When `refresh=false` (default on Settings page load): returns cached live list if warm, else curated catalog — **zero outbound network traffic**.
- When `refresh=true`: requires `require_local_client` + rate limit; for remote providers with `needs_key == "required"` (OpenAI, Gemini), returns `source="curated"` + `warning="key_missing"` if key is absent (OpenRouter's `/models` works with or without a key, subject to user clicking Refresh).

---

## 4. Proposed Frontend Design (`ModelSelect.tsx`)

Create `frontend/src/features/settings/ModelSelect.tsx` and wire it into `ProviderForm.tsx`:

1. **Standard Providers (`gemini`, `openai`, `anthropic`):**
   - Renders an accessible `<select>` (or searchable combobox when `models.length > 15`) grouped via `<optgroup>`:
     - **Recommended (fast & cost-efficient)**
     - **Other models**
     - **Custom model ID...** (switches to a validated text `<input>` pre-filled with current value, plus a *"Back to list"* button).
   - Displays compact inline metadata below the dropdown for the selected model: tier badge (`Fast` / `Balanced` / `Quality`), context length, and an informational note if `is_reasoning === true` (*"Reasoning model — may use more output tokens"*).
2. **Large-Catalog Provider (`openrouter`, or after live refresh with >15 models):**
   - Renders a lightweight, zero-dependency **searchable combobox** (filter input + accessible dropdown list with `aria-autocomplete="list"`, arrow-key navigation, Enter to select, Escape to close) filtering by model ID or label, plus a *"Use custom ID"* option when the typed query is a valid `MODEL_RE` string not in the list.
3. **"Refresh models" Button:**
   - Placed next to the selector whenever `supports_refresh === true` and `!locked("model")`.
   - Calls `GET /api/v1/settings/llm/providers/{id}/models?refresh=true` with a spinner and inline status/error message (e.g., *"Loaded 184 models from OpenRouter"* or *"Could not refresh; showing built-in list"*).
4. **Locked-by-Env & Legacy Values:**
   - If `locked("model")` is true (`RESUMATCH_LLM_MODEL` set in `.env`), disables the selector and Refresh button and shows the existing `lockedNote`.
   - If the user's currently saved `state.model` is not in the catalog, automatically renders it as the active option (`"<saved_id> (current)"`) so existing configs never break or reset silently.

---

## 5. Verification Plan

- **Backend tests (`backend/tests/api/test_llm_model_catalog.py`):**
  1. `GET /api/v1/settings/llm/providers/{openrouter,openai,gemini}/models` returns non-empty curated models with **0 outbound HTTP calls**.
  2. `?refresh=true` parses mocked OpenRouter, OpenAI, Gemini (`x-goog-api-key` header, strips `models/`), and Ollama responses, filters out non-chat/embedding models, caches results within TTL, and degrades gracefully to `curated_fallback` on provider error.
  3. SSRF guard (`netguard`) blocks private/disallowed URLs on live refresh for `openai_compatible`.
  4. `MODEL_RE` validation still accepts valid custom model IDs and rejects invalid ones (422).
- **Frontend tests (`frontend/src/features/settings/__tests__/ModelSelect.test.tsx` & `SettingsPage.test.tsx`):**
  1. Selecting `openrouter`, `openai`, or `gemini` displays the dropdown/combobox with curated models instead of a bare text input; selecting a model enables Save and submits the exact ID.
  2. Searching/filtering in OpenRouter combobox narrows options and selects via click or keyboard.
  3. Selecting *"Custom model ID..."* reveals the validated input; clicking *"Refresh models"* triggers `?refresh=true` and updates the list.
  4. Locked `model` field disables dropdown and Refresh button; unknown saved model ID is preserved without resetting.
