import type { CheckResult, GroupSummary, ResumeOut, ScanReport, SkillMatch } from "../api/types";

const hard = [
  "SQL", "Python", "Tableau", "Excel", "Power BI", "Statistics", "A/B Testing", "R",
  "Data Visualization", "ETL", "Snowflake", "Machine Learning", "Dashboards", "Git",
];
const soft = ["Communication", "Leadership", "Collaboration", "Problem Solving"];
const other = ["stakeholders", "insights", "roadmap", "cross-functional", "KPIs", "quarterly"];

function skill(display: string, category: SkillMatch["category"], i: number): SkillMatch {
  const matched = i % 3 !== 2;
  const jd = (i % 4) + 1;
  return {
    canonical: display.toLowerCase(),
    display,
    category,
    jd_count: jd,
    resume_count: matched ? (i % 3) + 1 : 0,
    matched,
    match_type: matched ? "exact" : "none",
    resume_spans: matched ? [[10 + i, 13 + i]] : [],
    jd_spans: Array.from({ length: jd }, (_, k) => [20 * (k + 1) + i, 20 * (k + 1) + i + 3] as [number, number]),
    importance: category === "hard" ? 1 : category === "soft" ? 0.75 : 0.5,
    excluded: false,
    credit: matched ? 1 : 0,
  };
}

const ids: [string, CheckResult["group"], CheckResult["status"]][] = [
  ["searchability.contact_email", "searchability", "pass"],
  ["searchability.contact_phone", "searchability", "pass"],
  ["searchability.contact_address", "searchability", "warn"],
  ["searchability.linkedin", "searchability", "info"],
  ["searchability.summary", "searchability", "pass"],
  ["searchability.section_headings", "searchability", "pass"],
  ["searchability.job_title_match", "searchability", "fail"],
  ["searchability.dates", "searchability", "pass"],
  ["searchability.education", "searchability", "pass"],
  ["recruiter.word_count", "recruiter", "pass"],
  ["recruiter.measurable_results", "recruiter", "warn"],
  ["recruiter.buzzwords", "recruiter", "pass"],
  ["recruiter.seniority", "recruiter", "info"],
  ["recruiter.web_presence", "recruiter", "pass"],
  ["formatting.file_type", "formatting", "pass"],
  ["formatting.fonts", "formatting", "pass"],
  ["formatting.tables", "formatting", "pass"],
  ["formatting.columns", "formatting", "pass"],
  ["formatting.images", "formatting", "pass"],
  ["formatting.header_footer", "formatting", "pass"],
  ["formatting.text_boxes", "formatting", "pass"],
];

const checks: CheckResult[] = ids.map(([id, group, status]) => ({
  id,
  group,
  title: id.split(".")[1]!.replace(/_/g, " "),
  status,
  message: `Sample message for ${id}.`,
  recommendation: status === "warn" || status === "fail" ? "Sample recommendation." : null,
  details: {},
  affects_score: group === "searchability",
}));

const skills = [
  ...hard.map((d, i) => skill(d, "hard", i)),
  ...soft.map((d, i) => skill(d, "soft", i)),
  ...other.map((d, i) => skill(d, "other", i)),
];

const groupSummary: GroupSummary[] = [
  { group: "searchability", total: 9, issues: 2 },
  { group: "hard_skills", total: 14, issues: hard.filter((_, i) => i % 3 === 2).length },
  { group: "soft_skills", total: 4, issues: 1 },
  { group: "recruiter", total: 5, issues: 1 },
  { group: "formatting", total: 7, issues: 0 },
];

export const sampleReport: ScanReport = {
  id: "5b0c7f0e-3d1b-4a52-9a7e-0f6f6f1d2c11",
  created_at: "2026-01-31T12:00:00Z",
  parent_scan_id: null,
  resume_id: "res-1",
  job_title: "Senior Data Analyst",
  company: "Acme",
  status: "saved",
  match_rate: 62,
  band: "medium",
  score_breakdown: {
    components: [
      { key: "hard_skills", weight: 0.5, score: 0.58, applicable: true },
      { key: "job_title", weight: 0.15, score: 0, applicable: true },
      { key: "education", weight: 0.1, score: 1, applicable: true },
      { key: "soft_skills", weight: 0.15, score: 0.75, applicable: true },
      { key: "other_keywords", weight: 0.1, score: 0.6, applicable: true },
    ],
    engine_version: "1.1.0",
    taxonomy_version: "2026.12-1",
  },
  skills,
  checks,
  group_summary: groupSummary,
  resume_text: "Jane Doe\njane@example.com\n\nSUMMARY\nData analyst with SQL and Python experience.",
  job_text: "Senior Data Analyst\nWe are looking for an analyst with SQL, Python and Tableau experience.",
  resume_source_type: "pdf",
  excluded_skills: [],
  warnings: [],
};

export const sampleResumes: ResumeOut[] = [
  {
    id: "res-1",
    created_at: "2026-01-30T10:00:00Z",
    name: "jane_doe_resume.pdf",
    source_type: "pdf",
    word_count: 612,
    page_count: 2,
    warnings: [],
  },
];
