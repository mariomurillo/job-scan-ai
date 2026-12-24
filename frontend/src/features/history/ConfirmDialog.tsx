import type { ReactNode } from "react";
import Button from "../../components/Button";
import { strings } from "../../strings";

interface Props {
  title: string;
  children: ReactNode;
  confirmLabel?: string;
  busy?: boolean;
  onConfirm?: () => void;
  onCancel: () => void;
  cancelLabel?: string;
}

export default function ConfirmDialog({ title, children, confirmLabel, busy, onConfirm, onCancel, cancelLabel }: Props) {
  return (
    <div
      style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.4)", display: "grid", placeItems: "center", zIndex: 10 }}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        style={{ background: "var(--color-surface)", borderRadius: "var(--radius)", padding: "var(--space-6)", maxWidth: 440, width: "90%" }}
      >
        <h2 style={{ marginTop: 0, fontSize: 18 }}>{title}</h2>
        <div style={{ marginBottom: "var(--space-4)" }}>{children}</div>
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <Button onClick={onCancel}>{cancelLabel ?? strings.common.cancel}</Button>
          {onConfirm && (
            <Button variant="danger" busy={busy} onClick={onConfirm}>
              {confirmLabel ?? strings.common.confirm}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
