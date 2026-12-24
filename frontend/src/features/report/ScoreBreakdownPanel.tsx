import type { ScoreBreakdown } from "../../api/types";
import { strings } from "../../strings";

export default function ScoreBreakdownPanel({ breakdown }: { breakdown: ScoreBreakdown }) {
  const t = strings.report;
  return (
    <div>
      <h3 style={{ fontSize: 15, margin: "0 0 var(--space-2)" }}>{t.breakdownTitle}</h3>
      <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
        <thead>
          <tr style={{ textAlign: "left" }}>
            <th scope="col">{t.component}</th>
            <th scope="col">{t.weight}</th>
            <th scope="col">{t.score}</th>
          </tr>
        </thead>
        <tbody>
          {breakdown.components.map((c) => (
            <tr key={c.key} style={{ color: c.applicable ? undefined : "var(--color-muted)" }}>
              <th scope="row" style={{ fontWeight: 400, textAlign: "left" }}>{t.components[c.key]}</th>
              {c.applicable ? (
                <>
                  <td>{Math.round(c.weight * 100)}%</td>
                  <td>{Math.round(c.score * 100)}%</td>
                </>
              ) : (
                <td colSpan={2}>{t.notApplicable}</td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ color: "var(--color-muted)", fontSize: 12 }}>{t.breakdownNote}</p>
    </div>
  );
}
