import type { DraftItem, SourceSpanOut } from "../../api/rewriteTypes";

export type Selection = { kind: "item"; id: string } | { kind: "span"; id: string } | null;

export interface SourceSegment {
  text: string;
  spanId: string | null;
  highlighted: boolean;
  dropped: boolean;
}

/** Span ids that the selection points at in the original. */
export function highlightedSpanIds(sel: Selection, items: DraftItem[]): Set<string> {
  if (!sel) return new Set();
  if (sel.kind === "span") return new Set([sel.id]);
  const it = items.find((i) => i.id === sel.id);
  return new Set(it ? it.sources : []);
}

/** Draft items that use a source span. */
export function itemsUsingSpan(items: DraftItem[], spanId: string): DraftItem[] {
  return items.filter((i) => i.sources.includes(spanId));
}

/** Split the original text by span so each piece can be highlighted, struck out or clicked. */
export function segmentSource(
  text: string,
  spans: SourceSpanOut[],
  highlight: Set<string>,
  dropped: Set<string>,
): SourceSegment[] {
  const sorted = [...spans].sort((a, b) => a.start - b.start || a.end - b.end);
  const out: SourceSegment[] = [];
  let pos = 0;
  for (const s of sorted) {
    if (s.start < pos || s.end <= s.start || s.end > text.length) continue;
    if (s.start > pos) out.push({ text: text.slice(pos, s.start), spanId: null, highlighted: false, dropped: false });
    out.push({ text: text.slice(s.start, s.end), spanId: s.id, highlighted: highlight.has(s.id), dropped: dropped.has(s.id) });
    pos = s.end;
  }
  if (pos < text.length) out.push({ text: text.slice(pos), spanId: null, highlighted: false, dropped: false });
  return out;
}

/** Spans of the original that no draft item uses, or that the engine reports as dropped. */
export function isUnused(spanId: string, items: DraftItem[], dropped: Set<string>): boolean {
  return dropped.has(spanId) && itemsUsingSpan(items, spanId).length === 0;
}
