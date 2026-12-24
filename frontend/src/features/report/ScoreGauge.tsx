import type { ScoreBand } from "../../api/types";
import { strings } from "../../strings";

const R = 54;
const C = 2 * Math.PI * R;
const COLOR: Record<ScoreBand, string> = { low: "fail", medium: "warn", high: "pass" };

function tick(pct: number) {
  const a = (pct / 100) * 2 * Math.PI - Math.PI / 2;
  return { x1: 70 + Math.cos(a) * 48, y1: 70 + Math.sin(a) * 48, x2: 70 + Math.cos(a) * 60, y2: 70 + Math.sin(a) * 60 };
}

export default function ScoreGauge({ matchRate, band }: { matchRate: number; band: ScoreBand }) {
  const pct = Math.max(0, Math.min(100, matchRate));
  const color = `var(--color-${COLOR[band]})`;
  return (
    <div style={{ textAlign: "center" }} data-band={band} className={`gauge-${band}`}>
      <svg
        width="160"
        height="160"
        viewBox="0 0 140 140"
        role="img"
        aria-label={strings.report.gaugeLabel(Math.round(pct))}
      >
        <circle cx="70" cy="70" r={R} fill="none" stroke="var(--color-border)" strokeWidth="10" />
        <circle
          cx="70"
          cy="70"
          r={R}
          fill="none"
          stroke={color}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${(pct / 100) * C} ${C}`}
          transform="rotate(-90 70 70)"
        />
        <line {...tick(50)} stroke="var(--color-muted)" strokeWidth="2" />
        <line {...tick(75)} stroke="var(--color-muted)" strokeWidth="2" />
        <text x="70" y="78" textAnchor="middle" fontSize="30" fontWeight="700" fill="var(--color-text)">
          {Math.round(pct)}%
        </text>
      </svg>
      <div style={{ fontWeight: 600, color }}>{strings.report.band[band]}</div>
      <div style={{ color: "var(--color-muted)", fontSize: 13 }}>{strings.report.aim}</div>
    </div>
  );
}
