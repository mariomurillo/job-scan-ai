import { useStats } from "../../api/history";
import Card from "../../components/Card";
import { strings } from "../../strings";

export default function StatsBar() {
  const { data } = useStats();
  const items: [string, number][] = [
    [strings.history.statsTotal, data?.total ?? 0],
    [strings.history.statsAverage, data?.average_match_rate ?? 0],
    [strings.history.statsBest, data?.best_match_rate ?? 0],
    [strings.history.statsHigh, data?.by_band.high ?? 0],
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "var(--space-3)" }}>
      {items.map(([label, n], i) => (
        <Card key={label}>
          <div style={{ color: "var(--color-muted)", fontSize: 13 }}>{label}</div>
          <div style={{ fontSize: 28, fontWeight: 600 }} data-testid={`stat-${i}`}>
            {n}
            {i === 1 || i === 2 ? "%" : ""}
          </div>
        </Card>
      ))}
    </div>
  );
}
