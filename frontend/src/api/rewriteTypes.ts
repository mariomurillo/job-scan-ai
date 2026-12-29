// Contracts of the rewrite API (plans 16e, 16c2). Mirrors backend/app/rewrite_api_schemas.py.
import type { ScoreComponent } from "./types";

export type Decision = "pending" | "accepted" | "rejected";
export type Op =
  | "keep"
  | "reorder"
  | "surface"
  | "rephrase"
  | "imply"
  | "compose_summary"
  | "condense"
  | "drop"
  | "normalize_heading"
  | "normalize_format"
  | "user_fact"
  | "user_contact";

export interface ImplicationHop {
  source: string;
  target: string;
  tier: "strong" | "likely";
  why: string;
}

export interface AppliedImplication {
  id: string;
  target: string;
  chain: ImplicationHop[];
  anchor: string;
  anchor_spans: string[];
  form: "skills_item" | "inline_paren" | "summary_paren";
  data_version: string;
}

export interface DraftItem {
  id: string;
  section: string;
  entry_id: string | null;
  role: string;
  text: string;
  sources: string[];
  op: Op;
  origin: "engine" | "llm" | "user";
  user_fact_id: string | null;
  implication: AppliedImplication | null;
  decision: Decision;
  reason: string;
}

export interface Change {
  id: string;
  op: Op;
  item_ids: string[];
  before: string | null;
  after: string | null;
  sources: string[];
  keywords: string[];
  reason: string;
  decision: Decision;
  implication: AppliedImplication | null;
}

export interface Gap {
  canonical: string;
  display: string;
  category: string;
  importance: number;
  suggestion: string;
  related_to: string[];
  fact_eligible: boolean;
  allowed_targets: FactTarget[];
  required: boolean;
}

export interface ImpliedSkill {
  canonical: string;
  display: string;
  importance: number;
  evidence: { kind: "direct" | "implied" | "none"; spans: string[]; chain: ImplicationHop[]; anchor: string | null };
  change_id: string | null;
  status: "proposed" | "accepted" | "rejected";
}

export interface TrustIssue {
  code: string;
  message: string;
}
export interface TrustReport {
  ok: boolean;
  blockers: TrustIssue[];
  warnings: TrustIssue[];
  coverage: number;
}

export type MessageCode = "improved" | "small_gain" | "no_gain" | "already_high";
export interface ScoreEstimate {
  before: number;
  after_all: number;
  after_accepted: number;
  after_resume_only: number; // plan 16c2: the backend always sends it
  components_before: ScoreComponent[];
  components_after: ScoreComponent[];
  gained: string[];
  gained_implied: string[];
  still_missing: string[];
  message_code: MessageCode;
  message: string;
  disclaimer: string;
}

export interface SourceSpanOut {
  id: string;
  start: number;
  end: number;
  kind: string;
}

// Plans 18a / 18d: a fact is linked to 1..3 experience entries (evidence only).
export type FactTarget = "skills" | "bullet";
export interface UserFactIn {
  canonical: string;
  target: FactTarget;
  entry_ids: string[];
  statement?: string | null;
  attested: boolean;
  expected_revision?: string;
}
export interface UserFact extends UserFactIn {
  id: string;
  created_at: string;
  has_number: boolean;
  display: string;
  needs_entry: boolean;
}
export interface EntryOption {
  id: string;
  label: string;
}

export interface FactsLimit {
  current: number;
  default: number;
  hard_max: number;
}

// Plan 17a2: the location the user confirmed (city + state code or listed country).
export interface UserLocationIn {
  city: string;
  region: string;
  attested: boolean;
}
export interface UserLocation extends UserLocationIn {
  created_at: string;
}

// Plans 17b / 17c2.
export type LengthStatus = "ok" | "fixed" | "partly_fixed" | "too_long_unfixable" | "too_short_info";
export interface LengthInfo {
  words_before: number;
  words_after_all: number;
  words_after_accepted: number;
  words_min: number;
  words_max: number;
  status: LengthStatus;
  drop_change_ids: string[];
}
export type PagesStatus = "in_range" | "fixed" | "partly_fixed" | "too_long_unfixable";
export interface PagesInfo {
  source_pages: number | null;
  estimated_before: number;
  estimated_after_all: number;
  estimated_after_accepted: number;
  target: number;
  density: "normal" | "compact";
  status: PagesStatus;
  is_estimate: boolean;
  drop_change_ids: string[];
  density_change_id: string | null;
}

// Plan 17d / 17d2 (ASSUMED from the plan text; reconcile with backend/app/rewrite_api_schemas.py).
export type ReportItemStatus = "fixed" | "proposed" | "needs_input" | "cannot_fix" | "not_applicable";
export type ReportItemAction = "location_form" | "facts_form" | "review_changes";
export interface ReportItem {
  check_id: string;
  title: string;
  check_status: "warn" | "fail";
  report_message: string;
  recommendation: string | null;
  status: ReportItemStatus;
  message: string;
  change_ids: string[];
  action: ReportItemAction | null;
}

export interface UnbackedSkill {
  item_id: string;
  text: string;
  change_id: string | null;
  user_fact_id: string | null;
}

export interface Rewrite {
  id: string;
  scan_id: string;
  status: "draft" | "applied";
  engine: string;
  created_at: string;
  updated_at: string;
  source: { text: string; spans: SourceSpanOut[] };
  items: DraftItem[];
  changes: Change[];
  dropped: string[];
  gaps: Gap[];
  implied: ImpliedSkill[];
  user_facts: UserFact[];
  entry_options: EntryOption[];
  facts_limit: FactsLimit;
  user_location: UserLocation | null;
  location_needed: boolean;
  location_options: string[];
  report_items: ReportItem[];
  unbacked_skills?: UnbackedSkill[];
  length: LengthInfo | null;
  pages: PagesInfo | null;
  implications_version: string;
  estimate: ScoreEstimate;
  preview_text: string;
  trust: TrustReport;
  warnings: string[];
  llm_rejected_edits: number;
  applied_scan_id: string | null;
  applied_resume_id: string | null;
}

export interface RewriteSummary {
  id: string;
  scan_id: string;
  status: string;
  engine: string;
  created_at: string;
  updated_at: string;
  before: number;
  after_accepted: number;
  after_all: number;
  pending: number;
  applied_scan_id: string | null;
}

export interface Eligibility {
  eligible: boolean;
  trust: TrustReport;
  llm: {
    available: boolean;
    provider: string;
    is_remote: boolean;
    resume_consent: boolean;
    needs_resume_consent: boolean;
    local_provider: string | null;
    reason: string | null;
  };
}

export interface RewriteOptions {
  polish_user_facts: boolean;
  reorder_bullets: boolean;
  compose_summary: boolean;
  align_terms: boolean;
  condense: boolean;
  drop_irrelevant: boolean;
  surface_implied: boolean;
  allow_likely: boolean;
  page_size: "A4" | "LETTER";
}

export type ExportFormat = "docx" | "txt" | "md" | "pdf";
export interface ApplyResult {
  scan_id: string;
  resume_id: string;
  match_rate: number;
}
export interface PatchBody {
  decisions?: { change_id: string; decision: "accepted" | "rejected" }[];
  accept_all?: boolean;
  reject_all?: boolean;
}
