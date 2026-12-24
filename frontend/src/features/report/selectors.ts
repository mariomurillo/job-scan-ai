import type { ScanReport, SkillCategory, SkillMatch } from "../../api/types";

export type SkillSort = "default" | "skill" | "resume" | "job";

export function skillsByCategory(report: ScanReport, category: SkillCategory): SkillMatch[] {
  return report.skills.filter((s) => s.category === category);
}

export function countMissing(skills: SkillMatch[]): number {
  return skills.filter((s) => !s.excluded && !s.matched).length;
}

export function countFound(skills: SkillMatch[]): number {
  return skills.filter((s) => !s.excluded && s.matched).length;
}

export function countActive(skills: SkillMatch[]): number {
  return skills.filter((s) => !s.excluded).length;
}

/** Excluded skills always go last. Default order: missing first, then importance desc. */
export function sortSkills(skills: SkillMatch[], by: SkillSort = "default", dir: 1 | -1 = 1): SkillMatch[] {
  const cmp = (a: SkillMatch, b: SkillMatch): number => {
    if (a.excluded !== b.excluded) return a.excluded ? 1 : -1;
    let r = 0;
    if (by === "skill") r = a.display.localeCompare(b.display) * dir;
    else if (by === "resume") r = (a.resume_count - b.resume_count) * dir;
    else if (by === "job") r = (a.jd_count - b.jd_count) * dir;
    else {
      if (a.matched !== b.matched) return a.matched ? 1 : -1;
      r = b.importance - a.importance;
    }
    return r !== 0 ? r : a.display.localeCompare(b.display);
  };
  return [...skills].sort(cmp);
}

export function checksByGroup(report: ScanReport, group: string) {
  return report.checks.filter((c) => c.group === group);
}

export type LlmInfo =
  | { state: "used"; provider: string }
  | { state: "unavailable" }
  | { state: "not_configured" };

/** Derived only from report.warnings (llm:<provider>, llm_unavailable, llm_not_configured). */
export function llmInfo(report: ScanReport): LlmInfo | null {
  const used = report.warnings.find((w) => w.startsWith("llm:"));
  if (used) return { state: "used", provider: used.slice(4) };
  if (report.warnings.includes("llm_not_configured")) return { state: "not_configured" };
  if (report.warnings.includes("llm_unavailable")) return { state: "unavailable" };
  return null;
}
