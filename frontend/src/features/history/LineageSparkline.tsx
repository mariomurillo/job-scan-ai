import { useEffect, useRef, useState } from "react";
import { useLineage } from "../../api/history";
import { strings } from "../../strings";

const W = 80;
const H = 24;

export function SparklineChart({ values, currentIndex }: { values: number[]; currentIndex: number }) {
  const step = values.length > 1 ? (W - 8) / (values.length - 1) : 0;
  const pts = values.map((v, i) => ({ x: 4 + i * step, y: 2 + (H - 4) * (1 - Math.max(0, Math.min(100, v)) / 100) }));
  return (
    <svg width={W} height={H} role="img" aria-label={strings.history.lineageLabel}>
      <title>{strings.history.lineageTitle(values)}</title>
      <polyline points={pts.map((p) => `${p.x},${p.y}`).join(" ")} fill="none" stroke="var(--color-muted)" strokeWidth="1.5" />
      {pts.map((p, i) => (
        <circle
          key={i}
          data-testid="spark-point"
          data-current={i === currentIndex || undefined}
          cx={p.x}
          cy={p.y}
          r={i === currentIndex ? 3.5 : 2}
          fill={i === currentIndex ? "var(--color-primary)" : "var(--color-muted)"}
        />
      ))}
    </svg>
  );
}

export default function LineageSparkline({ scanId }: { scanId: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (visible || !ref.current) return;
    const obs = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setVisible(true);
        obs.disconnect();
      }
    });
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [visible]);
  const { data } = useLineage(scanId, visible);
  const idx = data ? data.findIndex((i) => i.id === scanId) : -1;
  return (
    <span ref={ref} style={{ display: "inline-block", width: W, height: H }}>
      {data && data.length > 1 && <SparklineChart values={data.map((i) => i.match_rate)} currentIndex={idx} />}
    </span>
  );
}
