import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { suggestUserFact, suggestUserFactNote, type FactContextPreviewOut, type NoteSuggestionItem } from "../../api/rewrites";
import { useAddUserFact, usePreviewUserFactContext } from "../../api/rewriteHooks";
import type { EntryOption, FactTarget, FactsLimit, Gap, UserFact } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import EntryPicker, { MAX_ENTRIES } from "./EntryPicker";
import FactsLimitNotice from "./FactsLimitNotice";
import styles from "./DialogLayout.module.css";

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
const PLACEHOLDER_RE = /\[[^\]]+\]/;

function parseSuggestedNotes(raw: unknown): NoteSuggestionItem[] {
  if (!Array.isArray(raw)) return [];
  const items: NoteSuggestionItem[] = [];
  for (const entry of raw) {
    if (
      entry &&
      typeof entry === "object" &&
      typeof (entry as Record<string, unknown>).note === "string" &&
      typeof (entry as Record<string, unknown>).has_placeholders === "boolean" &&
      typeof (entry as Record<string, unknown>).focus === "string"
    ) {
      const item = entry as NoteSuggestionItem;
      if (item.note.trim()) items.push({ note: item.note, has_placeholders: item.has_placeholders, focus: item.focus });
    }
  }
  return items;
}

export default function UserFactForm({ rid, gap, entries, limit, count, onClose, existingFacts = [] }: { rid: string; gap: Gap; entries: EntryOption[]; limit: FactsLimit; count: number; onClose: () => void; existingFacts?: UserFact[] }) {
  const t = strings.rewrite.facts;
  const add = useAddUserFact(rid);
  const previewContext = usePreviewUserFactContext(rid);
  const allowed = gap.allowed_targets;
  const [target, setTarget] = useState<FactTarget>(allowed.includes("skills") || allowed.length === 0 ? "skills" : "bullet");
  const [entryIds, setEntryIds] = useState<string[]>([]);
  const [statement, setStatement] = useState("");
  const [attested, setAttested] = useState(false);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const [suggestContext, setSuggestContext] = useState("");
  const [suggestion, setSuggestion] = useState("");
  const [suggestionIsTemplate, setSuggestionIsTemplate] = useState(false);
  const [suggestionRevision, setSuggestionRevision] = useState<string | undefined>();
  const [contextMode, setContextMode] = useState<"note_only" | "selected_experience">("note_only");
  const [contextPreview, setContextPreview] = useState<FactContextPreviewOut | null>(null);
  const [previewInput, setPreviewInput] = useState<{ canonical: string; entryId: string; context: string } | null>(null);
  const [shareApproved, setShareApproved] = useState(false);
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [suggestError, setSuggestError] = useState("");
  const [noteSuggestions, setNoteSuggestions] = useState<NoteSuggestionItem[]>([]);
  const [noteSuggestionsSource, setNoteSuggestionsSource] = useState<"ai" | "template">("template");
  const [noteSuggestBusy, setNoteSuggestBusy] = useState(false);
  const [lastFailureReason, setLastFailureReason] = useState<string | undefined>();
  const suggestSeq = useRef(0);
  const previewSeq = useRef(0);
  const noteSeq = useRef(0);
  const noteTextareaRef = useRef<HTMLTextAreaElement>(null);
  const [errs, setErrs] = useState<{ field: Field; text: string } | null>(null);
  const previousCanonical = useRef(gap.canonical);
  const ref = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(document.activeElement);
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>("input")?.focus();
    const from = opener.current;
    return () => {
      suggestSeq.current += 1;
      noteSeq.current += 1;
      setTimeout(() => {
        const back = from instanceof HTMLElement && from.isConnected ? from : document.querySelector<HTMLElement>("#missing-skills");
        back?.focus();
      }, 0);
    };
  }, []);
  useEffect(() => {
    if (previousCanonical.current === gap.canonical) return;
    previousCanonical.current = gap.canonical;
    previewSeq.current += 1;
    suggestSeq.current += 1;
    noteSeq.current += 1;
    setTarget(gap.allowed_targets.includes("skills") || gap.allowed_targets.length === 0 ? "skills" : "bullet");
    setEntryIds([]);
    setStatement("");
    setAttested(false);
    setSuggestOpen(false);
    setSuggestContext("");
    setSuggestion("");
    setSuggestionRevision(undefined);
    setSuggestBusy(false);
    setSuggestError("");
    setNoteSuggestions([]);
    setNoteSuggestBusy(false);
    setLastFailureReason(undefined);
    setContextPreview(null);
    setPreviewInput(null);
    setShareApproved(false);
    setContextMode("note_only");
    setErrs(null);
  }, [gap.canonical, gap.allowed_targets]);
  const pickTarget = (tg: FactTarget) => {
    setTarget(tg);
    if (tg === "bullet") setEntryIds((ids) => ids.slice(0, 1));
  };
  const changeEntries = (ids: string[]) => {
    if (ids.join("\0") !== entryIds.join("\0")) {
      previewSeq.current += 1;
      suggestSeq.current += 1;
      noteSeq.current += 1;
      setSuggestion("");
      setSuggestionRevision(undefined);
      setSuggestError("");
      setSuggestBusy(false);
      setSuggestContext("");
      setNoteSuggestions([]);
      setNoteSuggestBusy(false);
      setLastFailureReason(undefined);
      setAttested(false);
      setContextPreview(null);
      setPreviewInput(null);
      setShareApproved(false);
    }
    setEntryIds(ids);
  };
  const requestSuggestion = async () => {
    const context = suggestContext.trim();
    const entryId = entryIds[0];
    if (!context) {
      setSuggestError(t.suggestionContextRequired);
      return;
    }
    if (!entryId) {
      setSuggestError(t.errors.entry_required ?? t.suggestionError);
      return;
    }
    if (PLACEHOLDER_RE.test(context)) {
      setSuggestError(t.notePlaceholdersRequired);
      return;
    }
    const preview = contextPreview;
    if (contextMode === "selected_experience") {
      if (!preview || !previewInput || previewInput.entryId !== entryId || previewInput.context !== context || previewInput.canonical !== gap.canonical) {
        setSuggestError(t.previewRequired);
        return;
      }
      if (!shareApproved) {
        setSuggestError(t.shareApprovalRequired);
        return;
      }
      if (preview.requires_consent && !preview.consent_valid) {
        setSuggestError(t.suggestionErrors.resume_consent_required ?? t.suggestionError);
        return;
      }
    }
    const seq = ++suggestSeq.current;
    const canonical = gap.canonical;
    setSuggestError("");
    setSuggestion("");
    setSuggestionRevision(undefined);
    setSuggestBusy(true);
    try {
      const result = await suggestUserFact(rid, {
        canonical,
        entry_id: entryId,
        context,
        ...(contextMode === "selected_experience" ? {
          context_mode: contextMode,
          draft_revision: preview?.draft_revision,
          preview_token: preview?.preview_token,
          consent_to_share: true,
        } : {}),
      });
      if (seq === suggestSeq.current) {
        if (!result.verified || !result.draft_revision) {
          setSuggestError(t.suggestionErrors[result.verification_code ?? ""] ?? t.unverifiedSuggestion);
        } else {
          setSuggestion(result.statement ?? "");
          setSuggestionIsTemplate(result.source === "template");
          setSuggestionRevision(result.draft_revision);
          setLastFailureReason(undefined);
          setNoteSuggestions([]);
        }
      }
    } catch (e) {
      if (seq === suggestSeq.current) {
        const code = e instanceof ApiError ? e.code : "";
        const details = e instanceof ApiError ? e.details : undefined;
        const vReason = typeof details?.verification_reason === "string" ? details.verification_reason : undefined;
        const tips = parseSuggestedNotes(details?.suggested_notes);
        if (["context_preview_invalid", "context_preview_outdated", "resume_consent_required"].includes(code)) {
          setContextPreview(null);
          setShareApproved(false);
        }
        setLastFailureReason(vReason);
        if (tips.length > 0) {
          setNoteSuggestions(tips);
          setNoteSuggestionsSource("template");
        }
        setSuggestError((vReason && t.verificationReasons[vReason]) ?? t.suggestionErrors[code] ?? t.suggestionError);
      }
    } finally {
      if (seq === suggestSeq.current) setSuggestBusy(false);
    }
  };
  const requestNoteSuggestions = async () => {
    const entryId = entryIds[0];
    if (!entryId) {
      setSuggestError(t.errors.entry_required ?? t.noteSuggestionError);
      return;
    }
    const seq = ++noteSeq.current;
    setNoteSuggestBusy(true);
    setSuggestError("");
    try {
      const result = await suggestUserFactNote(rid, {
        canonical: gap.canonical,
        entry_id: entryId,
        ...(suggestContext.trim() ? { draft_note: suggestContext.trim() } : {}),
        ...(lastFailureReason ? { failure_reason: lastFailureReason } : {}),
      });
      if (seq === noteSeq.current) {
        setNoteSuggestions(result.suggestions);
        setNoteSuggestionsSource(result.source);
      }
    } catch {
      if (seq === noteSeq.current) setSuggestError(t.noteSuggestionError);
    } finally {
      if (seq === noteSeq.current) setNoteSuggestBusy(false);
    }
  };
  const applyNoteSuggestion = (item: NoteSuggestionItem) => {
    previewSeq.current += 1;
    suggestSeq.current += 1;
    setSuggestContext(item.note);
    setSuggestError("");
    setSuggestion("");
    setSuggestionRevision(undefined);
    setSuggestBusy(false);
    setContextPreview(null);
    setPreviewInput(null);
    setShareApproved(false);
    noteTextareaRef.current?.focus();
  };
  const requestContextPreview = async () => {
    const context = suggestContext.trim();
    const entryId = entryIds[0];
    if (!context || !entryId) {
      setSuggestError(!context ? t.suggestionContextRequired : t.errors.entry_required ?? t.suggestionError);
      return;
    }
    setSuggestError("");
    const seq = ++previewSeq.current;
    setContextPreview(null);
    setPreviewInput(null);
    setShareApproved(false);
    setSuggestion("");
    try {
      const result = await previewContext.mutateAsync({ canonical: gap.canonical, entry_id: entryId, context, context_mode: "selected_experience" });
      if (seq === previewSeq.current) {
        setContextPreview(result);
        setPreviewInput({ canonical: gap.canonical, entryId, context });
      }
    } catch (e) {
      if (seq === previewSeq.current) {
        const code = e instanceof ApiError ? e.code : "";
        setSuggestError(t.suggestionErrors[code] ?? t.suggestionError);
      }
    }
  };
  const useSuggestion = () => {
    setStatement(suggestion);
    setAttested(false);
    setErrs(null);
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
      { canonical: gap.canonical, target, entry_ids: entryIds, statement: bullet ? statement : null, attested, ...(bullet && suggestionRevision ? { expected_revision: suggestionRevision } : {}) },
      {
        onSuccess: onClose,
        onError: (e) => {
          const code = e instanceof ApiError ? e.code : "";
          if (code === "rewrite_outdated") {
            setSuggestionRevision(undefined);
            setAttested(false);
          }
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
    const f = [...(ref.current?.querySelectorAll<HTMLElement>("input:not([disabled]),select:not([disabled]),textarea:not([disabled]),button:not([disabled]),a[href]") ?? [])];
    const first = f[0], last = f[f.length - 1];
    if (!first || !last) return;
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  const err = (f: Field) => errs?.field === f && <div role="alert" id={`err-${f}`} style={{ color: "var(--color-fail)" }}>{errs.text}</div>;
  const only = allowed.length === 1 ? allowed[0] : null;
  const targetOpts = (allowed.length ? allowed : (["skills", "bullet"] as FactTarget[]));
  const entryBulletCount =
    target === "bullet" && entryIds.length === 1
      ? existingFacts.filter((f) => f.target === "bullet" && f.entry_ids.includes(entryIds[0]!)).length
      : 0;
  return (
    <div className={styles.overlay}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="fact-title" onKeyDown={trap} className={styles.dialog}>
        <header className={styles.dialogHeader}><h2 id="fact-title" style={{ marginTop: 0 }}>{t.title(gap.display)}</h2></header>
        <div className={styles.dialogBody}>
          <FactsLimitNotice rid={rid} limit={limit} count={count} idPrefix="dialog-limit" />
          <form id="user-fact-form" onSubmit={submit} noValidate>
            <EntryPicker entries={entries} selected={entryIds} single={target === "bullet"} error={errs?.field === "entry" ? errs.text : undefined} onChange={changeEntries} />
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
                {entryBulletCount >= 2 && (
                  <p role="status" style={{ color: "var(--color-warn)", margin: "4px 0" }}>
                    {t.entryBulletLimitWarn(entryBulletCount)}
                  </p>
                )}
                <label htmlFor="fact-statement">{t.statementLabel} *</label>
                <textarea id="fact-statement" rows={3} maxLength={400} value={statement} onChange={(e) => { setStatement(e.target.value); setSuggestionRevision(undefined); setAttested(false); }} aria-required="true" aria-invalid={errs?.field === "statement"} aria-describedby="err-statement" style={{ width: "100%" }} />
                <small>{t.counter(statement.length)}</small>
                {gap.category === "soft" && <div style={{ margin: "8px 0" }}>
                  <Button type="button" aria-expanded={suggestOpen} onClick={() => {
                    if (!suggestOpen) setSuggestContext(statement);
                    previewSeq.current += 1;
                    noteSeq.current += 1;
                    setSuggestOpen((open) => !open);
                    setSuggestError("");
                    setSuggestion("");
                    setSuggestionRevision(undefined);
                    setNoteSuggestions([]);
                    setNoteSuggestBusy(false);
                    setLastFailureReason(undefined);
                    setContextPreview(null);
                    setShareApproved(false);
                    suggestSeq.current += 1;
                    setSuggestBusy(false);
                  }}>{t.suggest}</Button>
                </div>}
                {gap.category === "soft" && suggestOpen && <section aria-label={t.suggest} style={{ border: "1px solid var(--color-border)", padding: "var(--space-2)", margin: "8px 0" }}>
                  <label htmlFor="fact-suggest-context">{t.suggestionContextLabel}</label>
                  <textarea ref={noteTextareaRef} id="fact-suggest-context" rows={2} maxLength={500} value={suggestContext} onChange={(e) => {
                    if (e.target.value !== suggestContext) {
                      previewSeq.current += 1;
                      suggestSeq.current += 1;
                      setSuggestion("");
                      setSuggestionRevision(undefined);
                      setSuggestBusy(false);
                      setContextPreview(null);
                      setPreviewInput(null);
                      setShareApproved(false);
                    }
                    setSuggestContext(e.target.value);
                    setSuggestError("");
                  }} style={{ width: "100%" }} />
                  <small>{t.suggestionContextHint}</small>
                  <small style={{ display: "block", color: "var(--color-muted)" }}>{t.seniorityCalibrationHint}</small>
                  {PLACEHOLDER_RE.test(suggestContext) && <div role="status"><small>{t.notePlaceholderHint}</small></div>}
                  <div style={{ margin: "8px 0" }}>
                    <Button type="button" onClick={requestNoteSuggestions} busy={noteSuggestBusy} disabled={noteSuggestBusy || suggestBusy || entryIds.length !== 1}>{noteSuggestBusy ? t.suggestingNote : t.suggestNote}</Button>
                  </div>
                  {noteSuggestions.length > 0 && (
                    <div aria-live="polite" style={{ margin: "8px 0" }}>
                      <strong>{noteSuggestionsSource === "ai" ? t.noteSuggestionsTitle : t.noteSuggestionsTemplateTitle}</strong>
                      <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 6 }}>
                        {noteSuggestions.map((item, idx) => (
                          <button
                            key={`${item.focus}-${idx}`}
                            type="button"
                            onClick={() => applyNoteSuggestion(item)}
                            style={{ textAlign: "left", padding: "6px 8px", border: "1px solid var(--color-border)", background: "transparent", cursor: "pointer" }}
                          >
                            {item.note}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  <fieldset style={{ border: 0, padding: 0, margin: "8px 0" }}>
                    <legend>{t.contextModeLegend}</legend>
                    <label style={{ display: "block" }}><input type="radio" name="fact-context-mode" checked={contextMode === "note_only"} onChange={() => { previewSeq.current += 1; setContextMode("note_only"); setContextPreview(null); setPreviewInput(null); setShareApproved(false); setSuggestion(""); setSuggestionRevision(undefined); }} /> {t.noteOnlyChoice}</label>
                    <label style={{ display: "block" }}><input type="radio" name="fact-context-mode" checked={contextMode === "selected_experience"} onChange={() => { previewSeq.current += 1; setContextMode("selected_experience"); setContextPreview(null); setPreviewInput(null); setShareApproved(false); setSuggestion(""); setSuggestionRevision(undefined); }} /> {t.experienceContextChoice}</label>
                  </fieldset>
                  <p><small>{t.suggestionPrivacy} <a href="/settings" target="_blank" rel="noopener noreferrer">{t.settingsLink}</a></small></p>
                  {contextMode === "note_only" ? (
                    <Button type="button" onClick={requestSuggestion} busy={suggestBusy} disabled={suggestBusy || entryIds.length !== 1}>{t.generateSuggestion}</Button>
                  ) : (
                    <>
                      <Button type="button" onClick={requestContextPreview} busy={previewContext.isPending} disabled={previewContext.isPending || suggestBusy || entryIds.length !== 1}>{t.previewSharedContext}</Button>
                      {contextPreview && <div aria-label={t.redactedPreviewTitle} style={{ border: "1px solid var(--color-border)", padding: "var(--space-2)", marginTop: 8 }}>
                        <strong>{t.redactedPreviewTitle}</strong>
                        <pre style={{ whiteSpace: "pre-wrap", font: "inherit" }}>{contextPreview.preview_text}</pre>
                        <small>{contextPreview.provider === "ollama" || !contextPreview.requires_consent ? t.localContextNotice : t.remoteContextNotice}</small>
                        {contextPreview.requires_consent && !contextPreview.consent_valid && <p role="alert">{t.suggestionErrors.resume_consent_required} <a href="/settings" target="_blank" rel="noopener noreferrer">{t.settingsLink}</a></p>}
                        <label style={{ display: "block", margin: "8px 0" }}><input type="checkbox" checked={shareApproved} disabled={contextPreview.requires_consent && !contextPreview.consent_valid} onChange={(e) => setShareApproved(e.target.checked)} /> {t.shareApprovalLabel}</label>
                        <Button type="button" onClick={requestSuggestion} busy={suggestBusy} disabled={suggestBusy || !shareApproved || (contextPreview.requires_consent && !contextPreview.consent_valid)}>{t.generateSuggestion}</Button>
                      </div>}
                    </>
                  )}
                  {suggestError && <div role="alert" style={{ color: "var(--color-fail)" }}>{suggestError}</div>}
                  {suggestion && <div aria-live="polite" style={{ marginTop: 8 }}>
                    <strong>{suggestionIsTemplate ? t.templateSuggestionPreview : t.suggestionPreview}</strong>
                    <p>{suggestion}</p>
                    <Button type="button" onClick={useSuggestion}>{t.useSuggestion}</Button>
                  </div>}
                </section>}
                {err("statement")}
              </div>
            )}
            <label style={{ display: "block", margin: "8px 0" }}>
              <input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} aria-required="true" aria-invalid={errs?.field === "attested"} aria-describedby="err-attested" /> {t.attestLabel}
            </label>
            {err("attested")}
            {errs?.field === "form" && !(count >= limit.current && errs.text === t.limit.reached(limit.current)) && err("form")}
          </form>
        </div>
        <div className={styles.dialogFooter}>
          <Button onClick={onClose}>{t.cancel}</Button>
          <Button variant="primary" type="submit" form="user-fact-form" busy={add.isPending}>{t.submit}</Button>
        </div>
      </div>
    </div>
  );
}
