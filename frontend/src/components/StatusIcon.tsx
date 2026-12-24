import type { CheckStatus } from "../api/types";

const GLYPH: Record<CheckStatus, { ch: string; label: string }> = {
  pass: { ch: "\u2713", label: "Passed" },
  warn: { ch: "\u25B2", label: "Warning" },
  fail: { ch: "\u2715", label: "Failed" },
  info: { ch: "i", label: "Information" },
};

export default function StatusIcon({ status }: { status: CheckStatus }) {
  const g = GLYPH[status];
  return (
    <span role="img" aria-label={g.label} style={{ color: `var(--color-${status})`, fontWeight: 700 }}>
      {g.ch}
    </span>
  );
}
