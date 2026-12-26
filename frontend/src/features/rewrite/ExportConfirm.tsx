import { useEffect, useRef } from "react";
import type { EntryOption, ImpliedSkill, UserFact, UserLocation } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { usedAt } from "./factLabels";

export default function ExportConfirm({ implied, facts, entries = [], location = null, onBack, onConfirm }: { implied: ImpliedSkill[]; facts: UserFact[]; entries?: EntryOption[]; location?: UserLocation | null; onBack: () => void; onConfirm: () => void }) {
  const t = strings.rewrite.export;
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.querySelector<HTMLElement>("button")?.focus(), []);
  const trap = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") return onBack();
    if (e.key !== "Tab") return;
    const f = [...(ref.current?.querySelectorAll<HTMLElement>("button") ?? [])];
    const first = f[0], last = f[f.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.4)", display: "grid", placeItems: "center", zIndex: 50 }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="confirm-title" onKeyDown={trap} style={{ background: "var(--color-surface)", padding: "var(--space-4)", borderRadius: "var(--radius)", width: "min(520px, 92vw)" }}>
        <h2 id="confirm-title" style={{ marginTop: 0 }}>{t.confirmTitle}</h2>
        <p>{t.confirmBody(implied.length, facts.length, location != null)}</p>
        <ul>
          {implied.map((i) => <li key={`i-${i.canonical}`}>{i.display}</li>)}
          {facts.map((f) => <li key={`f-${f.id}`}>{f.statement ?? (f.display || f.canonical)}{f.entry_ids.length > 0 && ` — ${usedAt(f, entries)}`}</li>)}
          {location && <li key="loc">{strings.rewrite.location.exportLine(`${location.city}, ${location.region}`)}</li>}
        </ul>
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <Button onClick={onBack}>{t.confirmBack}</Button>
          <Button variant="primary" onClick={onConfirm}>{t.confirmGo}</Button>
        </div>
      </div>
    </div>
  );
}
