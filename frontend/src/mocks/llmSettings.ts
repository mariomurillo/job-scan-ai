import { http, HttpResponse } from "msw";
import type { LlmMeta, LlmSettings, LlmSettingsIn, LlmTestResult, ProviderInfo, ProviderState } from "../api/types";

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
  info({ id: "gemini", label: "Google Gemini", default_model: "gemini-3.5-flash-lite", default_base_url: "https://generativelanguage.googleapis.com", key_help_url: "https://aistudio.google.com/apikey" }),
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
export let testResult: unknown = { ok: true, latency_ms: 412, model: "gemini-3.5-flash-lite" };

export function setMockLlmSettings(s: LlmSettings) {
  current = s;
}
export function setMockTestResult(r: unknown) {
  testResult = r;
}
export function resetLlmMock() {
  current = initialLlmSettings();
  lastPut = null;
  testResult = { ok: true, latency_ms: 412, model: "gemini-3.5-flash-lite" };
}

export function mockLlmMeta(): LlmMeta {
  const p = current.providers.find((x) => x.id === current.provider);
  const label = mockProviders.find((x) => x.id === current.provider)?.label ?? current.provider;
  return { provider: current.provider, label, is_remote: !!p?.is_remote, usable: current.provider === "none" ? true : !!p?.usable };
}

export const llmSettingsHandlers = [
  http.get(`${B}/providers`, () => HttpResponse.json({ items: mockProviders })),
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
