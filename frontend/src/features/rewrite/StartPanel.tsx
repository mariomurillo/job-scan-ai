import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useCreateRewrite, useRewriteEligibility, useScanRewrites } from "../../api/rewriteHooks";
import type { RewriteOptions } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import Card from "../../components/Card";
import ErrorBanner from "../../components/ErrorBanner";
import Spinner from "../../components/Spinner";
import { strings } from "../../strings";
import { rewriteError } from "./errors";
import ResumeConsentBox from "./ResumeConsentBox";
import TrustBlocker from "./TrustBlocker";
import layout from "./DialogLayout.module.css";

const DEFAULTS: Partial<RewriteOptions> = {
  reorder_bullets: true,
  compose_summary: true,
  surface_implied: true,
  condense: false,
  page_size: "A4",
};

export default function StartPanel({ scanId }: { scanId: string }) {
  const t = strings.rewrite;
  const nav = useNavigate();
  const elig = useRewriteEligibility(scanId);
  const drafts = useScanRewrites(scanId);
  const create = useCreateRewrite(scanId);
  const [opts, setOpts] = useState<Partial<RewriteOptions>>(DEFAULTS);
  const [useAi, setUseAi] = useState(false);
  const didInitAi = useRef(false);
  useEffect(() => {
    const llm = elig.data?.llm;
    if (!llm || didInitAi.current) return;
    didInitAi.current = true;
    if (llm.available && (!llm.is_remote || llm.resume_consent)) {
      setUseAi(true);
    }
  }, [elig.data]);
  const toggle = (k: keyof RewriteOptions) => setOpts((o) => ({ ...o, [k]: !o[k] }));

  if (elig.isLoading) return <Spinner label={t.checking} />;
  if (elig.error) return <ErrorBanner message={rewriteError(elig.error)} onRetry={() => void elig.refetch()} />;
  const e = elig.data;
  if (!e) return null;
  if (!e.eligible) return <TrustBlocker trust={e.trust} scanId={scanId} />;

  const llm = e.llm;
  const needConsent = useAi && llm.available && llm.is_remote && !llm.resume_consent;
  const go = () => create.mutate({ options: opts, useLlm: useAi && llm.available }, { onSuccess: (rw) => nav(`/rewrites/${rw.id}`) });
  const box = (k: keyof RewriteOptions, label: string, note?: string) => (
    <label style={{ display: "block", margin: "6px 0" }}>
      <input type="checkbox" checked={!!opts[k]} onChange={() => toggle(k)} /> {label}
      {note && <span style={{ color: "var(--color-muted)" }}> ({note})</span>}
    </label>
  );
  return (
    <div className={layout.startPanel} style={{ display: "grid", gap: "var(--space-4)" }}>
      <Card title={t.startTitle}>
        <p>{t.promise}</p>
        <fieldset style={{ border: 0, padding: 0 }}>
          <legend>{t.optionsLegend}</legend>
          {box("reorder_bullets", t.optReorder)}
          {box("compose_summary", t.optSummary)}
          {box("surface_implied", t.optImplied)}
          {box("condense", t.optCondense, t.optCondenseNote)}
          <label>
            {t.pageSize}{" "}
            <select
              value={opts.page_size}
              onChange={(ev) => setOpts((o) => ({ ...o, page_size: ev.target.value as "A4" | "LETTER" }))}
            >
              <option value="A4">{t.pageA4}</option>
              <option value="LETTER">{t.pageLetter}</option>
            </select>
          </label>
        </fieldset>
        {llm.available && (
          <fieldset style={{ border: 0, padding: 0 }}>
            <label style={{ display: "block", margin: "6px 0" }}>
              <input type="checkbox" checked={useAi} onChange={() => setUseAi((v) => !v)} /> {t.ai.option}
              <span style={{ color: "var(--color-muted)" }}> ({t.ai.optionNote})</span>
            </label>
            {useAi && !llm.is_remote && <p>{t.ai.localOnly}</p>}
            {useAi && llm.is_remote && (
              <ResumeConsentBox provider={llm.provider} checked={llm.resume_consent} scanId={scanId} />
            )}
            {useAi && llm.is_remote && llm.local_provider && <p>{t.ai.suggestLocal(llm.local_provider)}</p>}
          </fieldset>
        )}
        {create.error && <ErrorBanner message={rewriteError(create.error)} />}
        <div className={layout.startActions}>
          <Button variant="primary" busy={create.isPending} disabled={needConsent} onClick={go}>
            {create.isPending ? t.generating : t.generate}
          </Button>
        </div>
      </Card>
      {drafts.data && drafts.data.items.length > 0 && (
        <Card title={t.existingDrafts}>
          <ul>
            {drafts.data.items.map((d) => (
              <li key={d.id}>
                {t.draftRow(new Date(d.updated_at).toLocaleDateString(), d.status, d.pending)}{" "}
                <Link to={`/rewrites/${d.id}`}>{t.openDraft}</Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
