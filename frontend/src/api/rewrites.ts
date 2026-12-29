import { API_BASE, ApiError, jsonInit, request } from "./client";
import type {
  ApplyResult,
  Eligibility,
  ExportFormat,
  PatchBody,
  Rewrite,
  RewriteOptions,
  RewriteSummary,
  UserFactIn,
  UserLocationIn,
} from "./rewriteTypes";

const e = encodeURIComponent;

export const getEligibility = (scanId: string) => request<Eligibility>(`/scans/${e(scanId)}/rewrite/eligibility`);

export const createRewrite = (scanId: string, options: Partial<RewriteOptions>, useLlm = false) =>
  request<Rewrite>(`/scans/${e(scanId)}/rewrite`, jsonInit("POST", { options, use_llm: useLlm }));

export const listRewrites = (scanId: string) =>
  request<{ items: RewriteSummary[] }>(`/scans/${e(scanId)}/rewrites`);

export const getRewrite = (rid: string) => request<Rewrite>(`/rewrites/${e(rid)}`);

export const patchRewrite = (rid: string, body: PatchBody) =>
  request<Rewrite>(`/rewrites/${e(rid)}`, jsonInit("PATCH", body));

export const regenerateRewrite = (rid: string) => request<Rewrite>(`/rewrites/${e(rid)}/regenerate`, jsonInit("POST", {}));

export const applyRewrite = (rid: string) => request<ApplyResult>(`/rewrites/${e(rid)}/apply`, jsonInit("POST", {}));

export const deleteRewrite = (rid: string) => request<void>(`/rewrites/${e(rid)}`, { method: "DELETE" });

// Plan 16c2 (assumed shapes): POST /rewrites/{rid}/facts, DELETE /rewrites/{rid}/facts/{fid}, both return the draft.
export const addUserFact = (rid: string, body: UserFactIn) =>
  request<Rewrite>(`/rewrites/${e(rid)}/facts`, jsonInit("POST", body));

export interface FactSuggestionIn {
  canonical: string;
  entry_id: string;
  context: string;
  context_mode?: "note_only" | "selected_experience";
  draft_revision?: string;
  preview_token?: string;
  consent_to_share?: boolean;
}

export interface FactSuggestionOut {
  statement: string;
  source?: "ai" | "template";
  verified: boolean;
  draft_revision?: string;
  verification_code?: string | null;
}

export interface FactNoteSuggestionIn {
  canonical: string;
  entry_id: string;
  draft_note?: string;
  failure_reason?: string;
}

export interface NoteSuggestionItem {
  note: string;
  has_placeholders: boolean;
  focus: string;
}

export interface FactNoteSuggestionOut {
  suggestions: NoteSuggestionItem[];
  source: "ai" | "template";
  guidance?: string | null;
}

export interface FactContextPreviewIn {
  canonical: string;
  entry_id: string;
  context: string;
  context_mode: "note_only" | "selected_experience";
}

export interface FactContextPreviewOut {
  entry_id: string;
  draft_revision: string;
  provider: string;
  context_mode: "note_only" | "selected_experience";
  note: string;
  selected_bullets: string[];
  preview_text: string;
  preview_token: string;
  requires_consent: boolean;
  consent_valid: boolean;
}

export const previewUserFactContext = (rid: string, body: FactContextPreviewIn) =>
  request<FactContextPreviewOut>(`/rewrites/${e(rid)}/facts/suggest/context-preview`, jsonInit("POST", body));

/** Ask for one editable wording suggestion; this endpoint does not save a fact. */
export const suggestUserFact = (rid: string, body: FactSuggestionIn) =>
  request<FactSuggestionOut>(`/rewrites/${e(rid)}/facts/suggest`, jsonInit("POST", body));

/** Ask for editable note suggestions to help write a verifiable soft-skill note. */
export const suggestUserFactNote = (rid: string, body: FactNoteSuggestionIn) =>
  request<FactNoteSuggestionOut>(`/rewrites/${e(rid)}/facts/suggest-note`, jsonInit("POST", body));

export const deleteUserFact = (rid: string, fid: string) =>
  request<Rewrite>(`/rewrites/${e(rid)}/facts/${e(fid)}`, { method: "DELETE" });

function filenameOf(header: string | null, fallback: string): string {
  const m = /filename="?([^";]+)"?/.exec(header ?? "");
  return m?.[1] ?? fallback;
}

export interface ExportedFile {
  blob: Blob;
  filename: string;
  longDocument: boolean;
}

/** Export a reviewed draft; throws ApiError with the backend code on failure. */
export async function exportRewrite(rid: string, format: ExportFormat): Promise<ExportedFile> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/rewrites/${e(rid)}/export?format=${format}`, { method: "POST" });
  } catch {
    throw new ApiError(0, "network_error", "Network error");
  }
  if (!res.ok) {
    let code = "network_error";
    let message = `Unexpected response (${res.status})`;
    let details: Record<string, unknown> | undefined;
    try {
      const body = (await res.json()) as { error?: { code?: string; message?: string; details?: Record<string, unknown> } };
      if (body.error?.code) {
        code = body.error.code;
        message = body.error.message ?? "";
        details = body.error.details ?? undefined;
      }
    } catch {
      /* keep defaults */
    }
    throw new ApiError(res.status, code, message, undefined, details);
  }
  return {
    blob: await res.blob(),
    filename: filenameOf(res.headers.get("Content-Disposition"), `resume-tailored.${format}`),
    longDocument: res.headers.get("X-ResuMatch-Warning") === "long_document",
  };
}

/** Trigger a browser download of a blob. */
export function saveBlob(file: ExportedFile): void {
  const url = URL.createObjectURL(file.blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = file.filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const setFactsLimit = (rid: string, maxFacts: number) =>
  request<Rewrite>(`/rewrites/${e(rid)}/facts/limit`, jsonInit("PATCH", { max_facts: maxFacts }));

export const putLocation = (rid: string, body: UserLocationIn) =>
  request<Rewrite>(`/rewrites/${e(rid)}/location`, jsonInit("PUT", body));

export const deleteLocation = (rid: string) => request<Rewrite>(`/rewrites/${e(rid)}/location`, { method: "DELETE" });
