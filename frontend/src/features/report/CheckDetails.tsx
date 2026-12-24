import { strings } from "../../strings";

type D = Record<string, unknown>;
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const str = (v: unknown): string => (typeof v === "string" || typeof v === "number" ? String(v) : "");

function Chips({ label, items }: { label: string; items: unknown[] }) {
  if (items.length === 0) return null;
  return (
    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
      <strong>{label}:</strong>
      {items.map((i, k) => (
        <span key={k} style={{ border: "1px solid var(--color-border)", borderRadius: 12, padding: "0 8px" }}>
          {str(i)}
        </span>
      ))}
    </div>
  );
}

function List({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <ul style={{ margin: "4px 0", paddingLeft: 20 }}>
      {items.map((i, k) => (
        <li key={k}>{i}</li>
      ))}
    </ul>
  );
}

export default function CheckDetails({ id, details }: { id: string; details: D }) {
  const t = strings.report;
  if (id === "recruiter.resume_tone") {
    const items = arr(details.phrases ?? details.items).map((p) => {
      if (p && typeof p === "object") {
        const o = p as D;
        return `${str(o.phrase)} (${str(o.count)})`;
      }
      return str(p);
    });
    return <List items={items} />;
  }
  if (id === "recruiter.measurable_results") return <List items={arr(details.examples).map(str)} />;
  if (id === "searchability.section_headings") {
    return (
      <div style={{ display: "grid", gap: 4 }}>
        <Chips label={t.headingsFound} items={arr(details.found)} />
        <Chips label={t.headingsMissing} items={arr(details.missing)} />
        <Chips label={t.headingsNonstandard} items={arr(details.nonstandard)} />
      </div>
    );
  }
  if (id === "formatting.fonts") {
    const items = arr(details.fonts).map((f) => {
      if (f && typeof f === "object") {
        const o = f as D;
        const pct = typeof o.percent === "number" ? o.percent : typeof o.pct === "number" ? o.pct : null;
        return `${str(o.name ?? o.font)}${pct !== null ? ` (${Math.round(pct)}%)` : ""}`;
      }
      return str(f);
    });
    return <List items={items} />;
  }
  return null;
}
