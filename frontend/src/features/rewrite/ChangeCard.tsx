import type { Change } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";

interface Props {
  change: Change;
  active: boolean;
  highlighted?: boolean;
  disabled: boolean;
  onDecide: (id: string, d: "accepted" | "rejected") => void;
  onFocusCard: (id: string) => void;
}

export default function ChangeCard({ change: c, active, highlighted = false, disabled, onDecide, onFocusCard }: Props) {
  const t = strings.rewrite.review;
  const isDensity = c.id === "c_density";
  const name = c.id === "c_density" ? strings.rewrite.labels.density : (strings.rewrite.labels[c.op] ?? c.op);
  const state = c.decision === "accepted" ? t.decisionAccepted : c.decision === "rejected" ? t.decisionRejected : t.decisionPending;
  return (
    <li
      data-change-id={c.id}
      data-highlighted={highlighted ? "true" : undefined}
      aria-label={`${name}: ${state}`}
      tabIndex={-1}
      onFocus={() => onFocusCard(c.id)}
      style={{
        listStyle: "none",
        border: `${highlighted ? 3 : 1}px solid ${active || highlighted ? "var(--color-primary)" : "var(--color-border)"}`,
        borderRadius: "var(--radius)",
        padding: "var(--space-3)",
        marginBottom: 8,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
        <strong>{name}</strong>
        <span>{state}</span>
      </div>
      {c.before != null && (
        <p style={{ margin: "6px 0" }}>
          <em>{t.before}: </em>
          {isDensity ? c.before : <del>{c.before}</del>}
        </p>
      )}
      {c.after != null && (
        <p style={{ margin: "6px 0" }}>
          <em>{t.after}: </em>
          {c.after}
        </p>
      )}
      {c.reason && (
        <p style={{ margin: "6px 0", color: "var(--color-muted)" }}>
          {t.reason}: {c.reason}
        </p>
      )}
      {c.keywords.length > 0 && (
        <p style={{ margin: "6px 0" }}>
          {t.keywords}: {c.keywords.join(", ")}
        </p>
      )}
      <div style={{ display: "flex", gap: 8 }}>
        <Button variant="primary" disabled={disabled || c.decision === "accepted"} onClick={() => onDecide(c.id, "accepted")}>
          {t.accept}
        </Button>
        <Button disabled={disabled || c.decision === "rejected"} onClick={() => onDecide(c.id, "rejected")}>
          {t.reject}
        </Button>
      </div>
    </li>
  );
}
