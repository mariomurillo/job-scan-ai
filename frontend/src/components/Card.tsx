import type { ReactNode } from "react";

export default function Card({ title, badge, children }: { title?: string; badge?: ReactNode; children: ReactNode }) {
  return (
    <section
      aria-label={title}
      style={{
        background: "var(--color-surface)",
        border: "1px solid var(--color-border)",
        borderRadius: "var(--radius)",
        padding: "var(--space-4)",
      }}
    >
      {title && (
        <h2 style={{ margin: "0 0 var(--space-3)", fontSize: 18 }}>
          {title}
          {badge}
        </h2>
      )}
      {children}
    </section>
  );
}
