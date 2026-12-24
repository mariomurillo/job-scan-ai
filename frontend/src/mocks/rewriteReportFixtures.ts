// Synthetic "user case" draft for plans 17a-17e: no address, 1,240 words, 3 pages.
// The report_items shape follows plans 17d / 17d2 (assumed; reconcile with the real backend).
import type { LengthInfo, PagesInfo, ReportItem, Rewrite } from "../api/rewriteTypes";
import { sampleRewrite } from "./rewriteFixtures";

export const addressItem = (over: Partial<ReportItem> = {}): ReportItem => ({
  check_id: "searchability.contact_address",
  title: "Address",
  check_status: "warn",
  report_message: "No address or location was found.",
  recommendation: "Add your city and state or country, since recruiters often filter by location.",
  status: "needs_input",
  message: "We cannot know where you live. Confirm your city and state or country and we will add it to the contact line.",
  change_ids: [],
  action: "location_form",
  ...over,
});

export const wordItem = (over: Partial<ReportItem> = {}): ReportItem => ({
  check_id: "recruiter.word_count",
  title: "Word count",
  check_status: "warn",
  report_message: "The resume length is slightly outside the ideal range.",
  recommendation: "Aim for 400 to 1,000 words.",
  status: "proposed",
  message: "Words: 1240 \u2192 980. We propose removing bullets with no skill from the posting and no figure. Review each one.",
  change_ids: ["c2"],
  action: "review_changes",
  ...over,
});

export const pageItem = (over: Partial<ReportItem> = {}): ReportItem => ({
  check_id: "formatting.page_count",
  title: "Page count",
  check_status: "warn",
  report_message: "The resume is three pages long.",
  recommendation: "Keep your resume to one or two pages.",
  status: "proposed",
  message: "Estimated pages: 3 \u2192 2, with tighter spacing and by removing the proposed bullets. This is an estimate; the final count depends on your word processor.",
  change_ids: ["c2", "c_density"],
  action: "review_changes",
  ...over,
});

export const lengthInfo = (over: Partial<LengthInfo> = {}): LengthInfo => ({
  words_before: 1240, words_after_all: 980, words_after_accepted: 1240, words_min: 400, words_max: 1000, status: "fixed", drop_change_ids: ["c2"], ...over,
});

export const pagesInfo = (over: Partial<PagesInfo> = {}): PagesInfo => ({
  source_pages: 3, estimated_before: 3, estimated_after_all: 2, estimated_after_accepted: 3, target: 2, density: "compact",
  status: "fixed", is_estimate: true, drop_change_ids: ["c2"], density_change_id: "c_density", ...over,
});

export function userCaseRewrite(over: Partial<Rewrite> = {}): Rewrite {
  const base = sampleRewrite();
  return sampleRewrite({
    location_needed: true,
    report_items: [addressItem(), wordItem(), pageItem()],
    length: lengthInfo(),
    pages: pagesInfo(),
    changes: [
      ...base.changes,
      { id: "c_density", op: "normalize_format", item_ids: [], before: "Standard spacing (11 pt, 20 mm margins)", after: "Compact spacing (10.5 pt, 15 mm margins)", sources: [], keywords: [], reason: "Slightly tighter spacing so the resume fits on fewer pages. The text is not changed and the font stays at 10 pt or larger.", decision: "pending", implication: null },
    ],
    ...over,
  });
}
