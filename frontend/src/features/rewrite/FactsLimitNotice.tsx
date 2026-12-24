import { useState } from "react";
import { useSetFactsLimit } from "../../api/rewriteHooks";
import type { FactsLimit } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { rewriteError } from "./errors";

/** Inline notice shown when the draft's facts limit is reached, with a control to raise it. */
export default function FactsLimitNotice({ rid, limit, count, disabled = false, idPrefix = "limit" }: { rid: string; limit: FactsLimit; count: number; disabled?: boolean; idPrefix?: string }) {
  const t = strings.rewrite.facts.limit;
  const set = useSetFactsLimit(rid);
  const min = limit.current + 1;
  const [raw, setRaw] = useState<string | null>(null);
  const [bad, setBad] = useState(false);
  if (count < limit.current) return null;
  const atMax = limit.current >= limit.hard_max;
  const shown = raw ?? String(Math.min(limit.current + 5, limit.hard_max));
  const id = `${idPrefix}-input`;
  const submit = (ev: React.FormEvent) => {
    ev.preventDefault();
    ev.stopPropagation();
    const n = Number(shown);
    if (!/^\d+$/.test(shown.trim()) || n < min || n > limit.hard_max) return setBad(true);
    setBad(false);
    set.mutate(n, { onSuccess: () => setRaw(null) });
  };
  return (
    <div role="group" aria-label={t.reached(limit.current)} data-testid="facts-limit-notice" style={{ border: "1px solid var(--color-border)", padding: "var(--space-2)", margin: "8px 0" }}>
      <p role="status" style={{ marginTop: 0 }}><strong>{t.reached(limit.current)}</strong></p>
      {atMax ? (
        <p>{t.hardMax(limit.hard_max)}</p>
      ) : (
        <div>
          <label htmlFor={id}>{t.label}</label>{" "}
          <input id={id} type="number" inputMode="numeric" min={min} max={limit.hard_max} step={1} value={shown} disabled={disabled || set.isPending} aria-invalid={bad} aria-describedby={`${id}-hint`}
            onChange={(e) => setRaw(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") submit(e); }} style={{ width: 80 }} />{" "}
          <Button aria-label={t.stepLabel} disabled={disabled || set.isPending} onClick={() => setRaw(String(Math.min(Number(shown || limit.current) + 5, limit.hard_max)))}>{t.step}</Button>{" "}
          <Button variant="primary" disabled={disabled} busy={set.isPending} onClick={submit}>{t.raise}</Button>
          <div id={`${id}-hint`}><small>{t.hint(min, limit.hard_max)}</small></div>
          {bad && <div role="alert" style={{ color: "var(--color-fail)" }}>{t.invalid(min, limit.hard_max)}</div>}
          {set.error && <div role="alert" style={{ color: "var(--color-fail)" }}>{rewriteError(set.error)}</div>}
        </div>
      )}
      <p><small>{t.honest}</small></p>
    </div>
  );
}
