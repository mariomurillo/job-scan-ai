// Synthetic rewrite data (no real resume content).
import type { Eligibility, EntryOption, Gap, Rewrite, UserFact } from "../api/rewriteTypes";

const LINES = [
  ["s1", "name", "Sample Person"],
  ["s2", "bullet", "Built dashboards on Spring Boot services"],
  ["s3", "bullet", "Wrote weekly reports for managers"],
  ["s4", "bullet", "Maintained a legacy wiki"],
] as const;

function build() {
  let text = "";
  const spans = LINES.map(([id, kind, t]) => {
    const start = text.length;
    text += t;
    const end = text.length;
    text += "\n";
    return { id, start, end, kind };
  });
  return { text, spans };
}

const hop = { source: "spring boot", target: "java", tier: "strong" as const, why: "Spring Boot applications are written in Java" };

export const sampleEligibility: Eligibility = {
  eligible: true,
  trust: { ok: true, blockers: [], warnings: [], coverage: 0.95 },
  llm: { available: false, provider: "none", is_remote: false, resume_consent: false, needs_resume_consent: false, local_provider: null, reason: null },
};

export const blockedEligibility: Eligibility = {
  eligible: false,
  trust: { ok: false, blockers: [{ code: "no_experience_section", message: "x" }], warnings: [], coverage: 0.3 },
  llm: { available: false, provider: "none", is_remote: false, resume_consent: false, needs_resume_consent: false, local_provider: null, reason: null },
};

export const sampleEntryOptions: EntryOption[] = [
  { id: "e1", label: "Data Analyst - Acme Synthetic Co - 2020 - 2023" },
  { id: "e2", label: "Support Engineer - Globex Demo - 2017 - 2020" },
  { id: "e3", label: 'MAR 2015 - JUL 2018 · "Technologies: Amazon Web Services…"' },
];

const g = (canonical: string, display: string, category: string, importance: number, allowed_targets: Gap["allowed_targets"], required = false): Gap => ({
  canonical, display, category, importance, suggestion: "", related_to: [], fact_eligible: allowed_targets.length > 0, allowed_targets, required,
});

/** Synthetic gaps covering every category the panel renders. */
export const mixedGaps: Gap[] = [
  g("jpa/hibernate", "JPA/Hibernate", "hard", 0.5, ["skills", "bullet"]),
  g("terraform", "Terraform", "hard", 0.4, ["skills", "bullet"], true),
  g("query optimization", "query optimization", "hard", 0.3, ["skills", "bullet"]),
  g("knowledge sharing", "Knowledge sharing", "soft", 0.6, ["bullet"]),
  g("build", "build", "other", 0.2, []),
];

export const needsEntryFact: UserFact = {
  id: "u9", canonical: "terraform", display: "Terraform", target: "skills", entry_ids: [], statement: null, attested: true,
  created_at: "2026-12-22T10:00:00Z", has_number: false, needs_entry: true,
};

export function sampleRewrite(over: Partial<Rewrite> = {}): Rewrite {
  const src = build();
  const base: Rewrite = {
    id: "rw-1",
    scan_id: "scan-1",
    status: "draft",
    engine: "deterministic",
    created_at: "2026-12-22T10:00:00Z",
    updated_at: "2026-12-22T10:00:00Z",
    source: src,
    items: [
      { id: "i1", section: "header", entry_id: null, role: "name", text: "Sample Person", sources: ["s1"], op: "keep", origin: "engine", user_fact_id: null, implication: null, decision: "accepted", reason: "" },
      { id: "h1", section: "experience", entry_id: "e1", role: "entry_title", text: "Data Analyst", sources: [], op: "keep", origin: "engine", user_fact_id: null, implication: null, decision: "accepted", reason: "" },
      { id: "h2", section: "experience", entry_id: "e1", role: "entry_company", text: "Acme Synthetic Co", sources: [], op: "keep", origin: "engine", user_fact_id: null, implication: null, decision: "accepted", reason: "" },
      { id: "h3", section: "experience", entry_id: "e1", role: "entry_dates", text: "2020 - 2023", sources: [], op: "keep", origin: "engine", user_fact_id: null, implication: null, decision: "accepted", reason: "" },
      { id: "i2", section: "experience", entry_id: "e1", role: "bullet", text: "Wrote weekly reports for managers", sources: ["s3"], op: "reorder", origin: "engine", user_fact_id: null, implication: null, decision: "pending", reason: "" },
      { id: "i3", section: "experience", entry_id: "e1", role: "bullet", text: "Built dashboards on Spring Boot (Java) services", sources: ["s2"], op: "imply", origin: "engine", user_fact_id: null, implication: null, decision: "pending", reason: "" },
    ],
    changes: [
      { id: "c1", op: "reorder", item_ids: ["i2"], before: "Wrote weekly reports for managers", after: "Wrote weekly reports for managers", sources: ["s3"], keywords: ["reporting"], reason: "Matches the job", decision: "pending", implication: null },
      { id: "c2", op: "drop", item_ids: [], before: "Maintained a legacy wiki", after: null, sources: ["s4"], keywords: [], reason: "Not relevant", decision: "pending", implication: null },
      { id: "c3", op: "imply", item_ids: ["i3"], before: "Built dashboards on Spring Boot services", after: "Built dashboards on Spring Boot (Java) services", sources: ["s2"], keywords: ["java"], reason: "", decision: "pending", implication: { id: "m1", target: "java", chain: [hop], anchor: "spring boot", anchor_spans: ["s2"], form: "inline_paren", data_version: "1" } },
    ],
    dropped: ["s4"],
    gaps: [{ canonical: "kubernetes", display: "Kubernetes", category: "hard", importance: 0.8, suggestion: "", related_to: ["Docker"], fact_eligible: true, allowed_targets: ["skills", "bullet"], required: false }],
    implied: [{ canonical: "java", display: "Java", importance: 0.9, evidence: { kind: "implied", spans: ["s2"], chain: [hop], anchor: "spring boot" }, change_id: "c3", status: "proposed" }],
    user_facts: [],
    entry_options: sampleEntryOptions,
    facts_limit: { current: 10, default: 10, hard_max: 50 },
    user_location: null,
    location_needed: false,
    location_options: ["Canada", "Colombia", "Mexico", "United States"],
    report_items: [],
    length: null,
    pages: null,
    implications_version: "1",
    estimate: { before: 35, after_all: 52, after_accepted: 35, after_resume_only: 35, components_before: [{ key: "hard_skills", weight: 0.5, score: 0.3, applicable: true }], components_after: [{ key: "hard_skills", weight: 0.5, score: 0.5, applicable: true }], gained: ["java"], gained_implied: ["java"], still_missing: ["kubernetes"], message_code: "improved", message: "", disclaimer: "" },
    preview_text: "",
    trust: sampleEligibility.trust,
    warnings: [],
    llm_rejected_edits: 0,
    applied_scan_id: null,
    applied_resume_id: null,
  };
  return { ...base, ...over };
}
