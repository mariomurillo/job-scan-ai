import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useAddUserFact } from "../../api/rewriteHooks";
import type { EntryOption, FactTarget, FactsLimit, Gap } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import EntryPicker, { MAX_ENTRIES } from "./EntryPicker";
import FactsLimitNotice from "./FactsLimitNotice";

type Field = "statement" | "attested" | "entry" | "target" | "form";

const FIELD_OF_API: Record<string, Field> = { statement: "statement", attested: "attested", entry_ids: "entry", target: "target", canonical: "form" };

const FIELD_OF: Record<string, Field> = {
  fact_not_attested: "attested",
  entry_not_found: "entry",
  fact_entry_required: "entry",
  fact_entry_count: "entry",
  fact_target_not_allowed: "target",
  fact_no_skills_section: "target",
};
const FORM_CODES = ["fact_limit", "fact_duplicate", "fact_unknown_skill", "rewrite_locked", "rewrite_outdated"];

export default function UserFactForm({ rid, gap, entries, limit, count, onClose }: { rid: string; gap: Gap; entries: EntryOption[]; limit: FactsLimit; count: number; onClose: () => void }) {
  const t = strings.rewrite.facts;
  const add = useAddUserFact(rid);
  const allowed = gap.allowed_targets;
  const [target, setTarget] = useState<FactTarget>(allowed.includes("skills") || allowed.length === 0 ? "skills" : "bullet");
  const [entryIds, setEntryIds] = useState<string[]>([]);
  const [statement, setStatement] = useState("");
  const [attested, setAttested] = useState(false);
  const [errs, setErrs] = useState<{ field: Field; text: string } | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(document.activeElement);
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>("input")?.focus();
    const from = opener.current;
    return () => {
      setTimeout(() => {
        const back = from instanceof HTMLElement && from.isConnected ? from : document.querySelector<HTMLElement>("#missing-skills");
        back?.focus();
      }, 0);
    };
  }, []);
  const pickTarget = (tg: FactTarget) => {
    setTarget(tg);
    if (tg === "bullet") setEntryIds((ids) => ids.slice(0, 1));
  };

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault();
    const bullet = target === "bullet";
    if (!attested) return setErrs({ field: "attested", text: t.errors.fact_not_attested ?? "" });
    if (entryIds.length === 0) return setErrs({ field: "entry", text: t.errors.entry_required ?? "" });
    if (entryIds.length > MAX_ENTRIES || (bullet && entryIds.length > 1)) return setErrs({ field: "entry", text: t.errors.fact_entry_count ?? "" });
    if (bullet && statement.length < 20) return setErrs({ field: "statement", text: t.errors.fact_too_short ?? "" });
    if (bullet && statement.length > 240) return setErrs({ field: "statement", text: t.errors.fact_too_long ?? "" });
    setErrs(null);
    add.mutate(
      { canonical: gap.canonical, target, entry_ids: entryIds, statement: bullet ? statement : null, attested },
      {
        onSuccess: onClose,
        onError: (e) => {
          const code = e instanceof ApiError ? e.code : "";
          const api = e instanceof ApiError && e.field ? FIELD_OF_API[e.field] : undefined;
          const fallback: Field = code.startsWith("fact_") && !FORM_CODES.includes(code) ? "statement" : "form";
          let text = rewriteError(e);
          const names = e instanceof ApiError ? e.details?.skills : undefined;
          if (code === "fact_extra_skill" && Array.isArray(names)) text = t.extraSkill(names.map(String));
          setErrs({ field: FIELD_OF[code] ?? (FORM_CODES.includes(code) ? "form" : api) ?? fallback, text });
        },
      },
    );
  };
  const trap = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") return onClose();
    if (e.key !== "Tab") return;
    const f = [...(ref.current?.querySelectorAll<HTMLElement>("input:not([disabled]),select,textarea,button:not([disabled])") ?? [])];
    const first = f[0], last = f[f.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const err = (f: Field) => errs?.field === f && <div role="alert" id={`err-${f}`} style={{ color: "var(--color-fail)" }}>{errs.text}</div>;
  const only = allowed.length === 1 ? allowed[0] : null;
  const targetOpts = (allowed.length ? allowed : (["skills", "bullet"] as FactTarget[]));
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.4)", display: "grid", placeItems: "center", zIndex: 50 }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="fact-title" onKeyDown={trap} style={{ background: "var(--color-surface)", padding: "var(--space-4)", borderRadius: "var(--radius)", width: "min(520px, 92vw)", maxHeight: "90vh", overflow: "auto" }}>
        <h2 id="fact-title" style={{ marginTop: 0 }}>{t.title(gap.display)}</h2>
        <FactsLimitNotice rid={rid} limit={limit} count={count} idPrefix="dialog-limit" />
        <form onSubmit={submit} noValidate>
          <EntryPicker entries={entries} selected={entryIds} single={target === "bullet"} error={errs?.field === "entry" ? errs.text : undefined} onChange={setEntryIds} />
          <fieldset aria-describedby={errs?.field === "target" ? "err-target" : undefined} style={{ border: 0, padding: 0 }}>
            <legend>{t.whereLegend} *</legend>
            {targetOpts.map((o) => (
              <label key={o} style={{ display: "block" }}>
                <input type="radio" name="where" checked={target === o} disabled={targetOpts.length === 1} onChange={() => pickTarget(o)} /> {o === "skills" ? t.whereSkills : t.whereBullet}
              </label>
            ))}
            {only === "bullet" && <small>{gap.category === "soft" ? t.onlyBullet : t.noSkillsSection}</small>}
            {target === "skills" && <p><small>{t.skillsNote}</small></p>}
            {err("target")}
          </fieldset>
          {target === "bullet" && (
            <div>
              <label htmlFor="fact-statement">{t.statementLabel} *</label>
              <textarea id="fact-statement" rows={3} maxLength={400} value={statement} onChange={(e) => setStatement(e.target.value)} aria-required="true" aria-invalid={errs?.field === "statement"} aria-describedby="err-statement" style={{ width: "100%" }} />
              <small>{t.counter(statement.length)}</small>
              {err("statement")}
            </div>
          )}
          <label style={{ display: "block", margin: "8px 0" }}>
            <input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} aria-required="true" aria-invalid={errs?.field === "attested"} aria-describedby="err-attested" /> {t.attestLabel}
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
