import { jsonInit, request } from "./client";
import type { LlmSettings, LlmSettingsIn, LlmTestResult, ProviderInfo, ProviderModels } from "./types";

const P = "/settings/llm";

export async function getLlmProviders(): Promise<ProviderInfo[]> {
  return (await request<{ items: ProviderInfo[] }>(`${P}/providers`)).items;
}

export const getLlmSettings = () => request<LlmSettings>(P);

export const putLlmSettings = (body: LlmSettingsIn) => request<LlmSettings>(P, jsonInit("PUT", body));

export const testLlm = (provider: string) => request<LlmTestResult>(`${P}/test`, jsonInit("POST", { provider }));

export const getProviderModels = (provider: string, refresh = false) =>
  request<ProviderModels>(
    `${P}/providers/${encodeURIComponent(provider)}/models${refresh ? "?refresh=true" : ""}`,
  );
