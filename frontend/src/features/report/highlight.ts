export type Segment = { text: string; highlighted: boolean };

export function buildSegments(text: string, spans: [number, number][]): Segment[] {
  const len = text.length;
  const clean = spans
    .map(([a, b]) => [Math.max(0, a), Math.min(len, b)] as [number, number])
    .filter(([a, b]) => b > a)
    .sort((x, y) => x[0] - y[0]);
  const merged: [number, number][] = [];
  for (const s of clean) {
    const last = merged[merged.length - 1];
    if (last && s[0] <= last[1]) last[1] = Math.max(last[1], s[1]);
    else merged.push([s[0], s[1]]);
  }
  const out: Segment[] = [];
  let pos = 0;
  for (const [a, b] of merged) {
    if (a > pos) out.push({ text: text.slice(pos, a), highlighted: false });
    out.push({ text: text.slice(a, b), highlighted: true });
    pos = b;
  }
  if (pos < len || out.length === 0) out.push({ text: text.slice(pos), highlighted: false });
  return out;
}
