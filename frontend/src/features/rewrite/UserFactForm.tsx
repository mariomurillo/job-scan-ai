import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useAddUserFact } from "../../api/rewriteHooks";
import type { DraftItem, FactsLimit, Gap } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import FactsLimitNotice from "./FactsLimitNotice";

export interface EntryOption {
  id: string;
  label: string;
}

export function entriesFromItems(items: DraftItem[]): EntryOption[] {
  const m = new Map<string, Record<string, string>>();
  for (const it of items) {
    if (!it.entry_id) continue;
    const e = m.get(it.entry_id) ?? {};
    if (["entry_title", "entry_company", "entry_dates"].includes(it.role)) e[it.role] = it.text;
    m.set(it.entry_id, e);
  }
  return [...m.entries()]
    .filter(([, e]) => Object.keys(e).length > 0)
    .map(([id, e]) => ({ id, label: strings.rewrite.facts.entryOption(e.entry_title ?? "", e.entry_company ?? "", e.entry_dates ?? "") }));
}

const FIELD_OF_API: Record<string, "statement" | "attested" | "entry"> = {
  statement: "statement",
  attested: "attested",
  entry_id: "entry",
};

const FIELD_OF: Record<string, "statement" | "attested" | "entry"> = {
  fact_not_attested: "attested",
  entry_not_found: "entry",
  entry_required: "entry",
};

export default function UserFactForm({ rid, gap, entries, limit, count, onClose }: { rid: string; gap: Gap; entries: EntryOption[]; limit: FactsLimit; count: number; onClose: () => void }) {
  const t = strings.rewrite.facts;
  const add = useAddUserFact(rid);
  const [target, setTarget] = useState<"skills" | "bullet">("skills");
  const [entryId, setEntryId] = useState("");
  const [statement, setStatement] = useState("");
  const [attested, setAttested] = useState(false);
  const [errs, setErrs] = useState<{ field: "statement" | "attested" | "entry" | "form"; text: string } | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.querySelector<HTMLElement>("input")?.focus(), []);

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!attested) return setErrs({ field: "attested", text: t.errors.fact_not_attested ?? "" });
    if (target === "bullet") {
      if (!entryId) return setErrs({ field: "entry", text: t.errors.entry_required ?? "" });
      if (statement.length < 20) return setErrs({ field: "statement", text: t.errors.fact_too_short ?? "" });
      if (statement.length > 240) return setErrs({ field: "statement", text: t.errors.fact_too_long ?? "" });
    }
    setErrs(null);
    add.mutate(
      { canonical: gap.canonical, target, entry_id: target === "bullet" ? entryId : null, statement: target === "bullet" ? statement : null, attested },
      {
        onSuccess: onClose,
        onError: (e) => {
          const code = e instanceof ApiError ? e.code : "";
          const api = e instanceof ApiError && e.field ? FIELD_OF_API[e.field] : undefined;
          setErrs({ field: FIELD_OF[code] ?? api ?? (code.startsWith("fact_") && !["fact_limit", "fact_duplicate", "fact_unknown_skill"].includes(code) ? "statement" : "form"), text: rewriteError(e) });
        },
      },
    );
  };
  const trap = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") return onClose();
    if (e.key !== "Tab") return;
    const f = [...(ref.current?.querySelectorAll<HTMLElement>("input,select,textarea,button:not([disabled])") ?? [])];
    const first = f[0], last = f[f.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const err = (f: string) => errs?.field === f && <div role="alert" id={`err-${f}`} style={{ color: "var(--color-fail)" }}>{errs.text}</div>;
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.4)", display: "grid", placeItems: "center", zIndex: 50 }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="fact-title" onKeyDown={trap} style={{ background: "var(--color-surface)", padding: "var(--space-4)", borderRadius: "var(--radius)", width: "min(520px, 92vw)" }}>
        <h2 id="fact-title" style={{ marginTop: 0 }}>{t.title(gap.display)}</h2>
        <FactsLimitNotice rid={rid} limit={limit} count={count} idPrefix="dialog-limit" />
        <form onSubmit={submit} noValidate>
          <p>{t.skillLabel}: <strong>{gap.display}</strong></p>
          <fieldset style={{ border: 0, padding: 0 }}>
            <legend>{t.whereLegend}</legend>
            <label><input type="radio" name="where" checked={target === "skills"} onChange={() => setTarget("skills")} /> {t.whereSkills}</label>{" "}
            <label><input type="radio" name="where" checked={target === "bullet"} onChange={() => setTarget("bullet")} /> {t.whereBullet}</label>
          </fieldset>
          {target === "bullet" && (
            <>
              <label>{t.entryLabel}{" "}
                <select value={entryId} onChange={(e) => setEntryId(e.target.value)} aria-invalid={errs?.field === "entry"} aria-describedby="err-entry">
                  <option value="" />
                  {entries.map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
                </select>
              </label>
              {err("entry")}
              <div>
                <label htmlFor="fact-statement">{t.statementLabel}</label>
                <textarea id="fact-statement" rows={3} maxLength={400} value={statement} onChange={(e) => setStatement(e.target.value)} aria-invalid={errs?.field === "statement"} aria-describedby="err-statement" style={{ width: "100%" }} />
                <small>{t.counter(statement.length)}</small>
                {err("statement")}
              </div>
            </>
          )}
          <label style={{ display: "block", margin: "8px 0" }}>
            <input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} aria-describedby="err-attested" /> {t.attestLabel}
          </label>
          {err("attested")}
          {errs?.field === "form" && !(count >= limit.current && errs.text === t.limit.reached(limit.current)) && err("form")}
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
            <Button onClick={onClose}>{t.cancel}</Button>
            <Button variant="primary" type="submit" busy={add.isPending}>{t.submit}</Button>
          </div>
        </form>
      </div>
    </div>
  );
}
