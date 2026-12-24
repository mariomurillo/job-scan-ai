import { Link, useNavigate } from "react-router-dom";
import { useDeleteScan, usePatchScan } from "../api/hooks";
import { useRewriteEligibility } from "../api/rewriteHooks";
import type { AppStatus, ScanReport } from "../api/types";
import Button from "../components/Button";
import { strings } from "../strings";
import styles from "./ReportPage.module.css";

const STATUSES: AppStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];

export default function ReportHeader({ report, onError }: { report: ScanReport; onError: () => void }) {
  const t = strings.report;
  const nav = useNavigate();
  const patch = usePatchScan();
  const del = useDeleteScan();
  const elig = useRewriteEligibility(report.id);
  const remove = () => {
    if (!window.confirm(t.confirmDelete)) return;
    del.mutate(report.id, { onSuccess: () => nav("/history"), onError });
  };
  return (
    <header className={styles.header}>
      <div>
        <h1 style={{ margin: 0 }}>{report.job_title || t.untitled}</h1>
        {report.company && <div style={{ color: "var(--color-muted)" }}>{report.company}</div>}
      </div>
      <div className={styles.actions}>
        <label>
          <span className={styles.srOnly}>{t.statusLabel}</span>
          <select
            aria-label={t.statusLabel}
            value={report.status}
            onChange={(e) => patch.mutate({ id: report.id, body: { status: e.target.value as AppStatus } }, { onError })}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>{t.status[s]}</option>
            ))}
          </select>
        </label>
        {elig.data &&
          (elig.data.eligible ? (
            <Link to={`/scans/${report.id}/rewrite`}>
              <Button variant="primary">{strings.rewrite.entry}</Button>
            </Link>
          ) : (
            <Link to={`/scans/${report.id}/rewrite`} style={{ color: "var(--color-muted)" }}>
              {strings.rewrite.entryUnavailable}
            </Link>
          ))}
        <Link to={`/?from=${report.id}`}>
          <Button>{t.rescan}</Button>
        </Link>
        <Button variant="danger" busy={del.isPending} onClick={remove}>{t.delete}</Button>
      </div>
    </header>
  );
}
