import type { DraftItem } from "../../api/rewriteTypes";
import { strings } from "../../strings";
import type { Selection } from "./provenance";

export function itemLabel(it: DraftItem): string | null {
  const t = strings.rewrite;
  if (it.origin === "user" || it.op === "user_fact") return t.labels.user_fact ?? null;
  if (it.origin === "llm") return t.aiLabel;
  return t.labels[it.op] ?? null;
}

interface Props {
  items: DraftItem[];
  selection: Selection;
  onSelect: (s: Selection) => void;
}

export default function DraftPane({ items, selection, onSelect }: Props) {
  const t = strings.rewrite;
  const groups: { section: string; items: DraftItem[] }[] = [];
  for (const it of items) {
    const g = groups[groups.length - 1];
    if (g && g.section === it.section) g.items.push(it);
    else groups.push({ section: it.section, items: [it] });
  }
  return (
    <div style={{ overflow: "auto", maxHeight: "70vh" }}>
      {groups.map((g, gi) => (
        <div key={gi} style={{ marginBottom: 8 }}>
          {g.items.map((it) => {
            const label = itemLabel(it);
            const active = selection?.kind === "item" && selection.id === it.id;
            return (
              <div key={it.id} style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                <button
                  type="button"
                  aria-describedby={label ? `lbl-${it.id}` : undefined}
                  aria-pressed={active}
                  aria-label={it.text.trim() ? undefined : t.removedItem}
                  data-item-id={it.id}
                  onClick={() => onSelect({ kind: "item", id: it.id })}
                  style={{
                    background: "none",
                    border: 0,
                    textAlign: "left",
                    font: "inherit",
                    padding: "2px 4px",
                    cursor: "pointer",
                    outline: active ? "2px solid var(--color-primary)" : undefined,
                    textDecoration: it.op === "rephrase" ? "underline" : undefined,
                    fontWeight: it.role === "heading" || it.role === "name" ? 700 : undefined,
                  }}
                >
                  {it.text}
                </button>
                {label && (
                  <small id={`lbl-${it.id}`} style={{ color: "var(--color-muted)" }}>
                    {"\u25CF "}
                    {label}
                    {it.decision === "rejected" ? ` (${t.rejectedTag})` : ""}
                  </small>
                )}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
