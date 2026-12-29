import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useDeleteRewrite, useDeleteUserFact, usePatchRewrite, useRegenerateRewrite, useRewrite } from "../api/rewriteHooks";
import type { Gap, PatchBody, Rewrite } from "../api/rewriteTypes";
import Button from "../components/Button";
import ErrorBanner from "../components/ErrorBanner";
import Spinner from "../components/Spinner";
import ChangeList from "../features/rewrite/ChangeList";
import { isCode, rewriteError } from "../features/rewrite/errors";
import ExportBar from "../features/rewrite/ExportBar";
import LengthSummary from "../features/rewrite/LengthSummary";
import LocationForm from "../features/rewrite/LocationForm";
import LocationPanel from "../features/rewrite/LocationPanel";
import ReportItemsPanel from "../features/rewrite/ReportItemsPanel";
import MissingSkillsPanel from "../features/rewrite/MissingSkillsPanel";
import ImpliedPanel from "../features/rewrite/ImpliedPanel";
import type { Selection } from "../features/rewrite/provenance";
import ScoreCompare from "../features/rewrite/ScoreCompare";
import SideBySide from "../features/rewrite/SideBySide";
import UserFactForm from "../features/rewrite/UserFactForm";
import UserFactList from "../features/rewrite/UserFactList";
import { strings } from "../strings";

function Review({ rw }: { rw: Rewrite }) {
  const t = strings.rewrite;
  const nav = useNavigate();
  const patch = usePatchRewrite(rw.id);
  const regen = useRegenerateRewrite(rw.id);
  const del = useDeleteRewrite(rw.id);
  const delFact = useDeleteUserFact(rw.id);
  const [sel, setSel] = useState<Selection>(null);
  const [factFor, setFactFor] = useState<Gap | null>(null);
  const [locOpen, setLocOpen] = useState(false);
  const [hl, setHl] = useState<string[]>([]);
  const locked = rw.status === "applied";
  const outdated = rw.warnings.includes("rewrite_outdated") || isCode(patch.error, "rewrite_outdated");
  const implOutdated = rw.warnings.includes("implications_outdated");
  const busy = patch.isPending || regen.isPending;
  const onPatch = (b: PatchBody) => patch.mutate(b);
  const remove = () => {
    if (window.confirm(t.confirmDelete)) del.mutate(undefined, { onSuccess: () => nav(`/scans/${rw.scan_id}`) });
  };
  const showChanges = (ids: string[]) => {
    setHl(ids);
    const el = document.querySelector<HTMLElement>(`[data-change-id="${ids[0]}"]`);
    el?.scrollIntoView?.({ block: "center" });
    el?.focus();
  };
  const openFacts = () => {
    const sec = document.querySelector<HTMLElement>("#missing-skills");
    sec?.scrollIntoView?.({ block: "center" });
    const btn = sec?.querySelector<HTMLElement>("[data-gap] button:not([disabled])");
    (btn ?? sec)?.focus();
  };
  const entries = rw.entry_options ?? [];
  const dropped = rw.warnings.filter((w) => w === "fact_dropped").length;
  const err = patch.error ?? regen.error ?? del.error;
  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <header style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <h1 style={{ margin: 0 }}>{t.reviewTitle}</h1>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <Link to={`/scans/${rw.scan_id}`}>{t.backToReport}</Link>
          <Button variant="danger" busy={del.isPending} onClick={remove}>{t.delete}</Button>
        </div>
      </header>
      {err && <ErrorBanner message={rewriteError(err)} />}
      {(outdated || implOutdated) && (
        <div role="alert" style={{ border: "1px solid var(--color-warn)", padding: "var(--space-3)", borderRadius: "var(--radius)" }}>
          <strong>{t.outdatedTitle}</strong> {outdated ? t.outdated : t.implicationsOutdated}{" "}
          <Button busy={regen.isPending} onClick={() => regen.mutate()}>{t.regenerate}</Button>
        </div>
      )}
      {rw.warnings.includes("llm_unavailable") && <p role="status">{t.ai.unavailableWarning}</p>}
      {rw.warnings.includes("llm_edits_dropped") && <p role="status">{t.ai.droppedWarning}</p>}
      {dropped > 0 && <p role="status">{t.facts.factDropped(dropped)}</p>}
      {rw.trust.warnings.filter((w) => t.trustNotes[w.code]).map((w) => (
        <p key={w.code} role="status" data-testid={`trust-note-${w.code}`}>{t.trustNotes[w.code]}</p>
      ))}
      {rw.llm_rejected_edits > 0 && <p role="status">{t.ai.rejected(rw.llm_rejected_edits)}</p>}
      {locked && (
        <p role="status">
          {t.applied}{" "}
          {rw.applied_scan_id && <Link to={`/scans/${rw.applied_scan_id}`}>{t.viewApplied}</Link>}
        </p>
      )}
      <ScoreCompare estimate={rw.estimate} hasFacts={rw.user_facts.length > 0} />
      <LengthSummary length={rw.length} pages={rw.pages} />
      <ReportItemsPanel items={rw.report_items ?? []} disabled={locked || outdated} onShowChanges={showChanges} onOpenLocation={() => setLocOpen(true)} onOpenFacts={openFacts} unbackedSkills={rw.unbacked_skills ?? []} onRejectSkillChange={(changeId) => onPatch({ decisions: [{ change_id: changeId, decision: "rejected" }] })} onDeleteSkillFact={(factId) => delFact.mutate(factId)} />
      <LocationPanel rid={rw.id} location={rw.user_location} needed={rw.location_needed} rowOffered={(rw.report_items ?? []).some((i) => i.action === "location_form")} disabled={locked || outdated} onAdd={() => setLocOpen(true)} />
      <SideBySide rewrite={rw} selection={sel} onSelect={setSel} />
      <ChangeList changes={rw.changes} highlightIds={hl} disabled={busy || locked || outdated} onPatch={onPatch} />
      <ImpliedPanel rewrite={rw} disabled={busy || locked || outdated} onPatch={onPatch} onSelect={setSel} />
      <UserFactList rid={rw.id} facts={rw.user_facts} entries={entries} limit={rw.facts_limit} disabled={locked} />
      <MissingSkillsPanel rid={rw.id} gaps={rw.gaps} implied={rw.implied} facts={rw.user_facts} limit={rw.facts_limit} hasEntries={entries.length > 0} disabled={locked || outdated} onHave={setFactFor} />
      {factFor && <UserFactForm rid={rw.id} gap={factFor} entries={entries} limit={rw.facts_limit} count={rw.user_facts.length} existingFacts={rw.user_facts} onClose={() => setFactFor(null)} />}
      {locOpen && <LocationForm rid={rw.id} options={rw.location_options ?? []} onClose={() => setLocOpen(false)} />}
      <ExportBar rewrite={rw} />
    </div>
  );
}

export default function RewritePage() {
  const { rid } = useParams();
  const q = useRewrite(rid);
  if (q.isPending) return <Spinner label={strings.rewrite.checking} />;
  if (q.isError) return <ErrorBanner message={rewriteError(q.error)} onRetry={() => void q.refetch()} />;
  return <Review rw={q.data} />;
}
