import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useApplyRewrite, useExportRewrite } from "../../api/rewriteHooks";
import type { ExportFormat, Rewrite } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import ErrorBanner from "../../components/ErrorBanner";
import { strings } from "../../strings";
import ExportConfirm from "./ExportConfirm";
import { rewriteError } from "./errors";

type Action = { kind: "export"; format: ExportFormat } | { kind: "apply" };

export default function ExportBar({ rewrite }: { rewrite: Rewrite }) {
  const t = strings.rewrite.export;
  const nav = useNavigate();
  const exp = useExportRewrite(rewrite.id);
  const apply = useApplyRewrite(rewrite.id);
  const [confirm, setConfirm] = useState<Action | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [pdfOff, setPdfOff] = useState(false);
  const [done, setDone] = useState("");
  const pending = rewrite.changes.filter((c) => c.decision === "pending").length;
  const outdated = rewrite.warnings.some((w) => w === "rewrite_outdated");
  const locked = rewrite.status === "applied";
  const reason = locked ? strings.rewrite.applied : outdated ? strings.rewrite.outdated : pending > 0 ? t.reviewRemaining(pending) : "";
  const off = reason !== "";
  const accepted = rewrite.implied.filter((i) => i.status === "accepted");
  const needsConfirm = accepted.length > 0 || rewrite.user_facts.length > 0 || rewrite.user_location != null;

  const run = (a: Action) => {
    setDone("");
    if (a.kind === "apply") {
      apply.mutate(undefined, { onSuccess: (r) => nav(`/scans/${r.scan_id}`) });
    } else {
      exp.mutate(a.format, {
        onSuccess: (f) => setDone(t.downloaded(f.filename)),
        onError: (e) => {
          if (e instanceof ApiError && e.code === "pdf_unavailable") setPdfOff(true);
        },
      });
    }
  };
  const start = (a: Action) => (needsConfirm && !confirmed ? setConfirm(a) : run(a));
  const err = exp.error ?? apply.error;
  const showErr = err && !(err instanceof ApiError && err.code === "pdf_unavailable" && pdfOff);
  const btn = (f: ExportFormat, label: string, primary = false) => (
    <Button
      variant={primary ? "primary" : "secondary"}
      disabled={off || (f === "pdf" && pdfOff)}
      aria-describedby={off || (f === "pdf" && pdfOff) ? "export-reason" : undefined}
      onClick={() => start({ kind: "export", format: f })}
    >
      {label}
    </Button>
  );
  return (
    <section aria-label={t.region} style={{ position: "sticky", bottom: 0, background: "var(--color-surface)", borderTop: "1px solid var(--color-border)", padding: "var(--space-3) 0", display: "grid", gap: 8 }}>
      {showErr && <ErrorBanner message={rewriteError(err)} />}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        {btn("docx", t.docx, true)}
        {btn("pdf", t.pdf)}
        {btn("txt", t.txt)}
        {btn("md", t.md)}
        <Button
          variant="primary"
          disabled={off}
          busy={apply.isPending}
          aria-describedby={off ? "export-reason" : undefined}
          onClick={() => start({ kind: "apply" })}
        >
          {apply.isPending ? t.applying : t.apply}
        </Button>
        <span id="export-reason" role="status">
          {reason || (pdfOff ? t.pdfUnavailable : done)}
        </span>
      </div>
      {confirm && (
        <ExportConfirm
          implied={accepted}
          facts={rewrite.user_facts}
          entries={rewrite.entry_options ?? []}
          location={rewrite.user_location}
          onBack={() => setConfirm(null)}
          onConfirm={() => {
            const a = confirm;
            setConfirmed(true);
            setConfirm(null);
            run(a);
          }}
        />
      )}
    </section>
  );
}
