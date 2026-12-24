import type { GroupSummary as Group } from "../../api/types";
import { strings } from "../../strings";

export default function GroupSummary({ groups }: { groups: Group[] }) {
  const go = (g: string) => document.getElementById(`section-${g}`)?.scrollIntoView?.({ behavior: "smooth" });
  return (
    <nav aria-label={strings.report.groupNav}>
      <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "var(--space-2)" }}>
        {groups.map((g) => {
          const empty = g.total === 0;
          const ratio = empty ? 0 : (g.total - g.issues) / g.total;
          const text = empty && g.group === "formatting" ? strings.report.formattingNeedsFile : g.issues > 0 ? strings.report.issues(g.issues) : strings.report.allGood;
          return (
            <li key={g.group}>
              <button
                type="button"
                onClick={() => go(g.group)}
                style={{ all: "unset", cursor: "pointer", display: "block", width: "100%" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                  <span style={{ fontWeight: 600 }}>{strings.report.groups[g.group]}</span>
                  <span style={{ color: g.issues > 0 ? "var(--color-fail)" : "var(--color-muted)" }}>{empty && g.group !== "formatting" ? strings.report.allGood : text}</span>
                </div>
                <div style={{ height: 6, background: "var(--color-border)", borderRadius: 3 }}>
                  <div
                    data-testid={`bar-${g.group}`}
                    style={{ height: 6, width: `${ratio * 100}%`, background: g.issues > 0 ? "var(--color-warn)" : "var(--color-pass)", borderRadius: 3 }}
                  />
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
