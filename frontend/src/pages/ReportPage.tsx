import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useScan } from "../api/hooks";
import { ApiError } from "../api/client";
import type { ScanReport, SkillMatch } from "../api/types";
import Card from "../components/Card";
import ErrorBanner from "../components/ErrorBanner";
import { errorMessage, strings } from "../strings";
import ChecksSection from "../features/report/ChecksSection";
import ContextDrawer from "../features/report/ContextDrawer";
import GroupSummary from "../features/report/GroupSummary";
import ScoreBreakdownPanel from "../features/report/ScoreBreakdownPanel";
import ScoreGauge from "../features/report/ScoreGauge";
import SkillsTable from "../features/report/SkillsTable";
import { LlmNotice, LlmPill } from "../features/report/LlmBadge";
import { checksByGroup, llmInfo, skillsByCategory } from "../features/report/selectors";
import ReportHeader from "./ReportHeader";
import styles from "./ReportPage.module.css";

function Report({ report }: { report: ScanReport }) {
  const t = strings.report;
  const [open, setOpen] = useState<SkillMatch | null>(null);
  const [failed, setFailed] = useState(false);
  const llm = llmInfo(report);
  const plainWarnings = report.warnings.filter((w) => !w.startsWith("llm"));
  const table = (cat: "hard" | "soft" | "other", title: string) => (
    <SkillsTable
      scanId={report.id}
      category={cat}
      title={title}
      badge={cat === "other" ? undefined : <LlmPill info={llm} />}
      skills={skillsByCategory(report, cat)}
      excludedSkills={report.excluded_skills}
      onOpen={setOpen}
    />
  );
  const checks = (g: "searchability" | "recruiter" | "formatting") => (
    <ChecksSection group={g} title={t.groups[g]} checks={checksByGroup(report, g)} />
  );
  return (
    <>
      <ReportHeader report={report} onError={() => setFailed(true)} />
      {failed && <ErrorBanner message={t.actionFailed} />}
      <div className={styles.layout}>
        <aside className={styles.side}>
          <Card>
            <ScoreGauge matchRate={report.match_rate} band={report.band} />
          </Card>
          <Card>
            <GroupSummary groups={report.group_summary} />
          </Card>
          <Card>
            <ScoreBreakdownPanel breakdown={report.score_breakdown} />
          </Card>
        </aside>
        <div className={styles.main}>
          {(plainWarnings.length > 0 || (llm && llm.state !== "used")) && (
            <ul className={styles.warnings} role="status">
              {plainWarnings.map((w) => (
                <li key={w}>{t.warnings[w] ?? w}</li>
              ))}
              <LlmNotice info={llm} />
            </ul>
          )}
          {checks("searchability")}
          {table("hard", t.groups.hard_skills)}
          {table("soft", t.groups.soft_skills)}
          <details id="section-other">
            <summary style={{ cursor: "pointer", fontWeight: 600, marginBottom: "var(--space-2)" }}>{t.groups.other}</summary>
            {table("other", "")}
          </details>
          {checks("recruiter")}
          {checks("formatting")}
        </div>
      </div>
      {open && (
        <ContextDrawer skill={open} resumeText={report.resume_text} jobText={report.job_text} onClose={() => setOpen(null)} />
      )}
    </>
  );
}

export default function ReportPage() {
  const { id } = useParams();
  const q = useScan(id);
  if (q.isPending) return <div className={styles.skeleton} role="status" aria-label={strings.report.loading} />;
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 404) {
      return (
        <div>
          <h1>{strings.report.notFound}</h1>
          <Link to="/history">{strings.report.backToHistory}</Link>
        </div>
      );
    }
    const code = q.error instanceof ApiError ? q.error.code : "generic";
    return <ErrorBanner message={errorMessage(code)} onRetry={() => void q.refetch()} />;
  }
  return <Report report={q.data} />;
}
