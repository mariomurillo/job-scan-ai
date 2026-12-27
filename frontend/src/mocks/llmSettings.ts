import { http, HttpResponse } from "msw";
import type {
  LlmMeta,
  LlmSettings,
  LlmSettingsIn,
  LlmTestResult,
  ProviderInfo,
  ProviderModels,
  ProviderState,
} from "../api/types";

const B = "/api/v1/settings/llm";
const err = (status: number, code: string, message: string, field?: string) =>
  HttpResponse.json({ error: { code, message, ...(field ? { field } : {}) } }, { status });

const info = (p: Partial<ProviderInfo> & { id: string; label: string }): ProviderInfo => ({
  locality: "remote",
  needs_key: "required",
  key_env: `RESUMATCH_${p.id.toUpperCase()}_API_KEY`,
  default_model: "default-model",
  default_base_url: null,
  base_url_editable: false,
  extra_fields: [],
  privacy_note: "The job description text is sent to this provider.",
  key_help_url: null,
  ...p,
});

export const mockProviders: ProviderInfo[] = [
  info({ id: "none", label: "Disabled", locality: "local", needs_key: "no", key_env: null, default_model: null, privacy_note: "Nothing is sent anywhere." }),
  info({ id: "ollama", label: "Ollama (local)", locality: "by_host", needs_key: "no", key_env: null, default_model: "llama3.2", default_base_url: "http://127.0.0.1:11434", base_url_editable: true }),
  info({ id: "gemini", label: "Google Gemini", default_model: "gemini-2.5-flash", default_base_url: "https://generativelanguage.googleapis.com", key_help_url: "https://aistudio.google.com/apikey" }),
  info({ id: "openai", label: "OpenAI", default_model: "gpt-4.1-mini", default_base_url: "https://api.openai.com/v1" }),
  info({ id: "openrouter", label: "OpenRouter", default_model: null, default_base_url: "https://openrouter.ai/api/v1" }),
  info({ id: "anthropic", label: "Anthropic Claude", default_model: "claude-haiku", default_base_url: "https://api.anthropic.com" }),
  info({ id: "azure_openai", label: "Azure OpenAI", default_model: null, default_base_url: null, base_url_editable: true, extra_fields: ["api_version"] }),
];

const state = (p: ProviderInfo, over: Partial<ProviderState> = {}): ProviderState => ({
  id: p.id,
  model: p.default_model,
  base_url: p.default_base_url,
  extra: {},
  is_remote: p.locality === "remote",
  consent: false,
  resume_consent: false,
  needs_key: p.needs_key,
  key_env: p.key_env,
  key_configured: p.needs_key === "no",
  key_hint: null,
  locked_fields: [],
  usable: p.needs_key === "no",
  reason: null,
  ...over,
});

export const initialLlmSettings = (): LlmSettings => ({
  provider: "none",
  bound_local: true,
  providers: mockProviders.map((p) =>
    state(p, p.id === "gemini" ? { key_configured: true, key_hint: "\u20269f2a", usable: true } : {}),
  ),
});

let current: LlmSettings = initialLlmSettings();
export let lastPut: LlmSettingsIn | null = null;
export const mockProviderModels: Record<string, ProviderModels> = {
  gemini: {
    provider: "gemini",
    source: "curated",
    supports_refresh: true,
    warning: null,
    models: [
      { id: "gemini-2.5-flash", label: "Gemini 2.5 Flash", tier: "balanced", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "gemini-2.5-flash-lite", label: "Gemini 2.5 Flash-Lite", tier: "fast", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "gemini-2.5-pro", label: "Gemini 2.5 Pro", tier: "quality", recommended: false, supports_json_schema: true, is_reasoning: true, context_length: 1000000 },
    ],
  },
  openai: {
    provider: "openai",
    source: "curated",
    supports_refresh: true,
    warning: null,
    models: [
      { id: "gpt-4.1-mini", label: "GPT-4.1 mini", tier: "balanced", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "gpt-4.1-nano", label: "GPT-4.1 nano", tier: "fast", recommended: false, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "o4-mini", label: "o4-mini", tier: "quality", recommended: false, supports_json_schema: true, is_reasoning: true, context_length: 200000 },
    ],
  },
  openrouter: {
    provider: "openrouter",
    source: "curated",
    supports_refresh: true,
    warning: null,
    models: [
      { id: "google/gemini-2.5-flash", label: "Google: Gemini 2.5 Flash", tier: "balanced", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "openai/gpt-4.1-mini", label: "OpenAI: GPT-4.1 mini", tier: "balanced", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 1000000 },
      { id: "anthropic/claude-sonnet-4.5", label: "Anthropic: Claude Sonnet 4.5", tier: "quality", recommended: false, supports_json_schema: true, is_reasoning: false, context_length: 200000 },
    ],
  },
  anthropic: {
    provider: "anthropic",
    source: "curated",
    supports_refresh: true,
    warning: null,
    models: [
      { id: "claude-haiku-4-5", label: "Claude Haiku 4.5", tier: "fast", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 200000 },
      { id: "claude-sonnet-4-5", label: "Claude Sonnet 4.5", tier: "quality", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 200000 },
    ],
  },
  ollama: {
    provider: "ollama",
    source: "curated",
    supports_refresh: true,
    warning: null,
    models: [
      { id: "llama3.2", label: "Llama 3.2", tier: "balanced", recommended: true, supports_json_schema: true, is_reasoning: false, context_length: 128000 },
    ],
  },
  azure_openai: {
    provider: "azure_openai",
    source: "curated",
    supports_refresh: false,
    warning: null,
    models: [],
  },
};

export let testResult: unknown = { ok: true, latency_ms: 412, model: "gemini-2.5-flash" };

export function setMockLlmSettings(s: LlmSettings) {
  current = s;
}
export function setMockTestResult(r: unknown) {
  testResult = r;
}
export function resetLlmMock() {
  current = initialLlmSettings();
  lastPut = null;
  testResult = { ok: true, latency_ms: 412, model: "gemini-2.5-flash" };
}

export function mockLlmMeta(): LlmMeta {
  const p = current.providers.find((x) => x.id === current.provider);
  const label = mockProviders.find((x) => x.id === current.provider)?.label ?? current.provider;
  return { provider: current.provider, label, is_remote: !!p?.is_remote, usable: current.provider === "none" ? true : !!p?.usable };
}

export const llmSettingsHandlers = [
  http.get(`${B}/providers`, () => HttpResponse.json({ items: mockProviders })),
  http.get(`${B}/providers/:id/models`, ({ params, request }) => {
    const id = String(params.id);
    const base: ProviderModels = mockProviderModels[id] ?? {
      provider: id,
      source: "curated",
      supports_refresh: false,
      warning: null,
      models: [],
    };
    const isRefresh = new URL(request.url).searchParams.get("refresh") === "true";
    return HttpResponse.json(isRefresh ? { ...base, source: "live" as const } : base);
  }),
  http.get(B, () => HttpResponse.json(current)),
  http.put(B, async ({ request }) => {
    const body = (await request.json()) as LlmSettingsIn;
    lastPut = body;
    const target = body.target ?? body.provider ?? current.provider;
    const t = current.providers.find((p) => p.id === target);
    if (!t) return err(404, "not_found", "Unknown provider.");
    const activating = body.provider && body.provider !== "none" ? body.provider : null;
    if (activating) {
      const a = current.providers.find((p) => p.id === activating);
      if (!a) return err(404, "not_found", "Unknown provider.");
      const consent = activating === target ? (body.consent ?? a.consent) : a.consent;
      if (a.is_remote && !consent) return err(409, "consent_required", "Consent required.");
      if (a.needs_key === "required" && !a.key_configured) return err(409, "key_missing", `Set ${a.key_env}.`);
    }
    current = {
      ...current,
      provider: body.provider ?? current.provider,
      providers: current.providers.map((p) =>
        p.id === target
          ? {
              ...p,
              model: body.model !== undefined ? body.model : p.model,
              base_url: body.base_url !== undefined ? body.base_url : p.base_url,
              extra: body.extra ?? p.extra,
              consent: body.consent ?? p.consent,
              resume_consent: body.resume_consent ?? p.resume_consent,
            }
          : p,
      ),
    };
    return HttpResponse.json(current);
  }),
  http.post(`${B}/test`, () => HttpResponse.json(testResult as LlmTestResult)),
];
