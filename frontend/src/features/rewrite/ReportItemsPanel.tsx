import { useEffect, useRef, useState } from "react";
import type { ReportItem } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";

interface Props {
  items: ReportItem[];
  disabled: boolean;
  onShowChanges: (ids: string[]) => void;
  onOpenLocation: () => void;
  onOpenFacts: () => void;
}

const COLORS: Record<string, string> = {
  fixed: "var(--color-pass)",
  proposed: "var(--color-primary)",
  needs_input: "var(--color-warn)",
  cannot_fix: "var(--color-fail)",
  not_applicable: "var(--color-muted)",
};

export default function ReportItemsPanel({ items, disabled, onShowChanges, onOpenLocation, onOpenFacts }: Props) {
  const t = strings.rewrite.report;
  const prev = useRef<Map<string, string> | null>(null);
  const [announce, setAnnounce] = useState("");
  useEffect(() => {
    const now = new Map(items.map((i) => [i.check_id, i.status]));
    if (prev.current) {
      const changed = items.filter((i) => prev.current?.has(i.check_id) && prev.current.get(i.check_id) !== i.status);
      if (changed.length) setAnnounce(changed.map((i) => t.statusAnnounce(i.title, t.status[i.status] ?? i.status)).join(". "));
    }
    prev.current = now;
  }, [items, t]);
  const handled = items.filter((i) => i.status === "fixed" || i.status === "proposed").length;
  return (
    <section aria-labelledby="report-items-title" style={{ border: "1px solid var(--color-border)", borderRadius: "var(--radius)", padding: "var(--space-4)", background: "var(--color-surface)" }}>
      <h2 id="report-items-title" style={{ margin: 0, fontSize: 18 }}>
        {t.title} {items.length > 0 && <small style={{ fontWeight: 400 }}>({t.handled(handled, items.length)})</small>}
      </h2>
      <p style={{ margin: "4px 0" }}>{t.subtitle}</p>
      <div role="status" style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>{announce}</div>
      {items.length === 0 && <p>{t.empty}</p>}
      <ul style={{ padding: 0, margin: 0 }}>
        {items.map((i) => (
          <li key={i.check_id} data-check-id={i.check_id} data-status={i.status} style={{ listStyle: "none", borderTop: "1px solid var(--color-border)", padding: "var(--space-2) 0" }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "baseline" }}>
              <strong>{i.title}</strong>
              <span style={{ color: COLORS[i.status], fontWeight: 600 }}>
                <span aria-hidden="true">{t.icons[i.status] ?? ""} </span>
                {t.status[i.status] ?? i.status}
              </span>
            </div>
            <p style={{ margin: "4px 0", color: "var(--color-muted)" }}>{i.report_message}</p>
            <p style={{ margin: "4px 0" }}>{i.message}</p>
            {i.action === "review_changes" && i.change_ids.length > 0 && (
              <Button aria-label={t.showChangesFor(i.title)} onClick={() => onShowChanges(i.change_ids)}>{t.showChanges}</Button>
            )}
            {i.action === "location_form" && (
              <Button disabled={disabled} onClick={onOpenLocation}>{t.addLocation}</Button>
            )}
            {i.action === "facts_form" && <Button onClick={onOpenFacts}>{t.addFacts}</Button>}
          </li>
        ))}
      </ul>
    </section>
  );
}
