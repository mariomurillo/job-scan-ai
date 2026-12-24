import type { ButtonHTMLAttributes } from "react";
import Spinner from "./Spinner";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger";
  busy?: boolean;
};

const COLORS = {
  primary: { background: "var(--color-primary)", color: "#fff", border: "1px solid var(--color-primary)" },
  secondary: { background: "var(--color-surface)", color: "var(--color-text)", border: "1px solid var(--color-border)" },
  danger: { background: "var(--color-surface)", color: "var(--color-fail)", border: "1px solid var(--color-fail)" },
};

export default function Button({ variant = "secondary", busy, disabled, children, style, ...rest }: Props) {
  const off = disabled || busy;
  return (
    <button
      type="button"
      {...rest}
      disabled={off}
      aria-busy={busy || undefined}
      style={{
        ...COLORS[variant],
        borderRadius: "var(--radius)",
        padding: "8px 16px",
        cursor: off ? "not-allowed" : "pointer",
        opacity: off ? 0.6 : 1,
        display: "inline-flex",
        gap: 8,
        alignItems: "center",
        ...style,
      }}
    >
      {busy && <Spinner />}
      {children}
    </button>
  );
}
