import type { ScoreEstimate } from "../../api/rewriteTypes";
import { strings } from "../../strings";

export default function ScoreCompare({ estimate, hasFacts }: { estimate: ScoreEstimate; hasFacts: boolean }) {
  const t = strings.rewrite.score;
  const e = estimate;
  const honest = e.message_code === "no_gain" || e.message_code === "small_gain";
  const names = e.components_after.length ? e.components_after : e.components_before;
  const before = new Map(e.components_before.map((c) => [c.key, c]));
  return (
    <section aria-label={t.region} style={{ border: "1px solid var(--color-border)", borderRadius: "var(--radius)", padding: "var(--space-4)", background: "var(--color-surface)" }}>
      <h2 style={{ margin: 0, fontSize: 18 }}>{t.title}</h2>
      <p aria-live="polite" style={{ fontSize: 20, margin: "8px 0" }}>
        {t.summary(e.before, e.after_accepted, e.after_all)}
      </p>
      <ul style={{ display: "flex", gap: 24, listStyle: "none", padding: 0, flexWrap: "wrap" }}>
        <li>{t.current}: <strong>{e.before}</strong></li>
        <li>{t.accepted}: <strong>{e.after_accepted}</strong></li>
        {!honest && <li>{t.all}: <strong>{e.after_all}</strong></li>}
        {hasFacts && (
          <>
            <li>{t.resumeOnly}: <strong>{e.after_resume_only}</strong></li>
            <li>{t.withYours}: <strong>{e.after_accepted}</strong></li>
          </>
        )}
      </ul>
      <p role="status">{t.messages[e.message_code] ?? ""}</p>
      <details>
        <summary>{t.components}</summary>
        <table>
          <tbody>
            {names.map((c) => (
              <tr key={c.key}>
                <th scope="row" style={{ textAlign: "left" }}>{t.componentNames[c.key] ?? c.key}</th>
                <td>
                  {c.applicable
                    ? `${Math.round((before.get(c.key)?.score ?? 0) * 100)} → ${Math.round(c.score * 100)}`
                    : t.notApplicable}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <p style={{ color: "var(--color-muted)", margin: 0 }}>{t.disclaimer}</p>
    </section>
  );
}
