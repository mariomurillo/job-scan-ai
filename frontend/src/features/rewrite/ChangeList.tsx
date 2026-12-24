import { useState } from "react";
import type { Change, PatchBody } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import ChangeCard from "./ChangeCard";

const ORDER = ["compose_summary", "surface", "reorder", "rephrase", "condense", "normalize_heading", "normalize_format", "user_fact", "user_contact", "other"];
const groupOf = (c: Change) => (ORDER.includes(c.op) ? c.op : "other");

interface Props {
  changes: Change[];
  disabled: boolean;
  highlightIds?: string[];
  onPatch: (body: PatchBody) => void;
}

/** Imply changes live in ImpliedPanel; "Accept all" never touches them. */
export default function ChangeList({ changes, disabled, highlightIds = [], onPatch }: Props) {
  const t = strings.rewrite.review;
  const [active, setActive] = useState<string | null>(null);
  const list = changes.filter((c) => c.op !== "imply");
  const pending = list.filter((c) => c.decision === "pending");
  const drops = list.filter((c) => c.op === "drop");
  const rest = list.filter((c) => c.op !== "drop");
  const decide = (id: string, d: "accepted" | "rejected") => onPatch({ decisions: [{ change_id: id, decision: d }] });
  const acceptAll = () => onPatch({ decisions: pending.map((c) => ({ change_id: c.id, decision: "accepted" as const })) });
  const rejectAll = () => onPatch({ decisions: pending.map((c) => ({ change_id: c.id, decision: "rejected" as const })) });

  const onKey = (e: React.KeyboardEvent) => {
    const tag = (e.target as HTMLElement).tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || e.ctrlKey || e.metaKey || e.altKey) return;
    const ids = list.map((c) => c.id);
    const i = active ? ids.indexOf(active) : -1;
    if (e.key === "j" || e.key === "k") {
      const n = ids[Math.min(ids.length - 1, Math.max(0, i + (e.key === "j" ? 1 : -1)))];
      if (!n) return;
      setActive(n);
      (e.currentTarget as HTMLElement).querySelector<HTMLElement>(`[data-change-id="${n}"]`)?.focus();
    } else if ((e.key === "a" || e.key === "r") && active && !disabled) {
      decide(active, e.key === "a" ? "accepted" : "rejected");
    }
  };
  const cards = (items: Change[]) => (
    <ul style={{ padding: 0, margin: 0 }}>
      {items.map((c) => (
        <ChangeCard key={c.id} change={c} active={active === c.id} highlighted={highlightIds.includes(c.id)} disabled={disabled} onDecide={decide} onFocusCard={setActive} />
      ))}
    </ul>
  );
  const groups = ORDER.map((g) => ({ g, items: rest.filter((c) => groupOf(c) === g) })).filter((x) => x.items.length);
  return (
    <section aria-label={t.changesRegion} onKeyDown={onKey}>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <h2 style={{ margin: 0, fontSize: 18 }}>{t.changesRegion}</h2>
        <span role="status">{t.pendingCount(pending.length, list.length)}</span>
        <Button disabled={disabled || pending.length === 0} onClick={acceptAll}>{t.acceptAll}</Button>
        <Button disabled={disabled || pending.length === 0} onClick={rejectAll}>{t.rejectAll}</Button>
      </div>
      <details>
        <summary>{strings.rewrite.shortcutsLink}</summary>
        <p>{strings.rewrite.shortcuts}</p>
      </details>
      {list.length === 0 && <p>{t.noChanges}</p>}
      {groups.map(({ g, items }) => (
        <div key={g}>
          <h3>{t.groupTitles[g]}</h3>
          {cards(items)}
        </div>
      ))}
      {drops.length > 0 && (
        <div>
          <h3>{t.dropGroup}</h3>
          {cards(drops)}
        </div>
      )}
    </section>
  );
}
