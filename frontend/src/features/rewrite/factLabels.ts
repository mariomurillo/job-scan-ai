import type { EntryOption, UserFact } from "../../api/rewriteTypes";
import { strings } from "../../strings";

/** "Used at: ..." line for a fact, from the entry labels (unknown ids get a neutral label). */
export function usedAt(f: UserFact, entries: EntryOption[]): string {
  const t = strings.rewrite.facts;
  const labels = f.entry_ids.map((id) => entries.find((e) => e.id === id)?.label ?? t.unknownEntry);
  return t.usedAt(labels);
}
