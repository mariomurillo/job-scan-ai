// Mirrors specs/01-contracts.md and plans/02 (snake_case, untransformed).
export type SourceType = "pdf" | "docx" | "text";
export type SkillCategory = "hard" | "soft" | "other";
export type CheckStatus = "pass" | "warn" | "fail" | "info";
export type CheckGroup = "searchability" | "recruiter" | "formatting";
export type ScoreBand = "low" | "medium" | "high";
export type AppStatus = "saved" | "applied" | "interviewing" | "offer" | "rejected";
export type MatchType = "exact" | "stem" | "none";
export type Span = [number, number];

export interface SkillMatch {
  canonical: string;
  display: string;
  category: SkillCategory;
  jd_count: number;
  resume_count: number;
  matched: boolean;
  match_type: MatchType;
  resume_spans: Span[];
  jd_spans: Span[];
  importance: number;
  excluded: boolean;
  credit: number;
}

export interface CheckResult {
  id: string;
  group: CheckGroup;
  title: string;
  status: CheckStatus;
  message: string;
  recommendation: string | null;
  details: Record<string, unknown>;
  affects_score: boolean;
}

export interface ScoreComponent {
  key: "hard_skills" | "job_title" | "education" | "soft_skills" | "other_keywords";
  weight: number;
  score: number;
  applicable: boolean;
}

export interface ScoreBreakdown {
  components: ScoreComponent[];
  engine_version: string;
  taxonomy_version: string;
}

export type SummaryGroup = "searchability" | "hard_skills" | "soft_skills" | "recruiter" | "formatting";

export interface GroupSummary {
  group: SummaryGroup;
  total: number;
  issues: number;
}

export interface ScanReport {
  id: string;
  created_at: string;
  parent_scan_id: string | null;
  resume_id: string;
  job_title: string | null;
  company: string | null;
  status: AppStatus;
  match_rate: number;
  band: ScoreBand;
  score_breakdown: ScoreBreakdown;
  skills: SkillMatch[];
  checks: CheckResult[];
  group_summary: GroupSummary[];
  resume_text: string;
  job_text: string;
  resume_source_type: SourceType;
  excluded_skills: string[];
  warnings: string[];
  notes?: string | null;
}

export interface ResumeOut {
  id: string;
  created_at: string;
  name: string;
  source_type: SourceType;
  word_count: number;
  page_count: number | null;
  warnings: string[];
}

export interface Meta {
  engine_version: string;
  taxonomy_version: string;
  limits: { max_upload_bytes: number; max_text_chars: number; min_job_text_chars: number };
  llm?: LlmMeta;
}

export interface ScanCreate {
  resume_id: string;
  job_text: string;
  job_title?: string | null;
  company?: string | null;
  parent_scan_id?: string | null;
}

export interface ScanPatch {
  status?: AppStatus;
  excluded_skills?: string[];
  notes?: string | null;
  job_title?: string | null;
  company?: string | null;
}

export interface ScanSummary {
  id: string;
  created_at: string;
  job_title: string | null;
  company: string | null;
  match_rate: number;
  band: ScoreBand;
  status: AppStatus;
  resume_id: string;
  resume_name: string;
  parent_scan_id: string | null;
}

export interface ScanListParams {
  limit?: number;
  offset?: number;
  status?: AppStatus;
  q?: string;
}

export interface ScanList {
  items: ScanSummary[];
  total: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string; field?: string | null; details?: Record<string, unknown> | null };
}

// --- LLM settings (plan 14a; contracts from plan 13c). No API keys ever travel here. ---
export interface LlmMeta {
  provider: string;
  label: string;
  is_remote: boolean;
  usable: boolean;
}

export interface ProviderInfo {
  id: string;
  label: string;
  adapter?: string;
  locality: "local" | "remote" | "by_host";
  needs_key: "no" | "optional" | "required";
  key_env: string | null;
  default_model: string | null;
  default_base_url: string | null;
  base_url_editable: boolean;
  extra_fields: string[];
  privacy_note: string;
  key_help_url: string | null;
}

export interface ProviderState {
  id: string;
  model: string | null;
  base_url: string | null;
  extra: Record<string, string>;
  is_remote: boolean;
  consent: boolean;
  resume_consent: boolean;
  needs_key: "no" | "optional" | "required";
  key_env: string | null;
  key_configured: boolean;
  key_hint: string | null;
  locked_fields: string[];
  usable: boolean;
  reason: string | null;
}

export interface LlmSettings {
  provider: string;
  bound_local: boolean;
  providers: ProviderState[];
}

export interface LlmSettingsIn {
  provider?: string;
  target?: string;
  model?: string | null;
  base_url?: string | null;
  extra?: Record<string, string>;
  consent?: boolean;
  resume_consent?: boolean;
}

export type LlmTestResult =
  | { ok: true; latency_ms: number; model: string }
  | { ok: false; code: string; message: string };

export type ModelTier = "fast" | "balanced" | "quality";

export interface ModelOption {
  id: string;
  label: string;
  tier: ModelTier;
  recommended: boolean;
  supports_json_schema: boolean;
  is_reasoning: boolean;
  context_length: number | null;
}

export interface ProviderModels {
  provider: string;
  source: "curated" | "live" | "curated_fallback";
  supports_refresh: boolean;
  warning: string | null;
  models: ModelOption[];
}
