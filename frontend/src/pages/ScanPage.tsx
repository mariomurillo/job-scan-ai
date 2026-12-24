import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { useCreateResumeText, useCreateScan, useMeta, useScan } from "../api/hooks";
import Button from "../components/Button";
import ErrorBanner from "../components/ErrorBanner";
import { errorMessage, strings } from "../strings";
import JobCard from "./JobCard";
import LlmNotice from "./LlmNotice";
import ResumeCard from "./ResumeCard";
import css from "./ScanPage.module.css";
import { isResumeReady, useScanForm } from "./scanForm";

const DEFAULT_LIMITS = { max_upload_bytes: 5 * 1024 * 1024, max_text_chars: 50000, min_job_text_chars: 100 };

export default function ScanPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const from = params.get("from");
  const { form, update } = useScanForm();
  const limits = useMeta().data?.limits ?? DEFAULT_LIMITS;
  const prev = useScan(from);
  const createResume = useCreateResumeText();
  const createScan = useCreateScan();

  const [resumeError, setResumeError] = useState<string | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const s = prev.data;
    if (!from || !s) return;
    update({
      jobText: s.job_text,
      jobTitle: s.job_title ?? "",
      company: s.company ?? "",
      resumeMode: "saved",
      resumeId: s.resume_id,
      parentScanId: from,
    });
  }, [from, prev.data]);

  const jobValid = form.jobText.length >= limits.min_job_text_chars && form.jobText.length <= limits.max_text_chars;
  const canScan = isResumeReady(form) && jobValid && !busy;

  const showError = (e: unknown) => {
    const err = e instanceof ApiError ? e : null;
    const msg = errorMessage(err?.code ?? "network_error", err?.message);
    if (err?.field === "resume_file" || err?.field === "resume_text") setResumeError(msg);
    else if (err?.field === "job_text") setJobError(msg);
    else setBanner(msg);
  };

  const submit = async () => {
    setResumeError(null);
    setJobError(null);
    setBanner(null);
    setBusy(true);
    try {
      let resumeId = form.resumeId;
      if (form.resumeMode === "paste") {
        resumeId = (await createResume.mutateAsync({ text: form.resumeText })).id;
      }
      const report = await createScan.mutateAsync({
        resume_id: resumeId as string,
        job_text: form.jobText,
        job_title: form.jobTitle.trim() || null,
        company: form.company.trim() || null,
        parent_scan_id: form.parentScanId,
      });
      navigate("/scans/" + report.id);
    } catch (e) {
      showError(e);
      setBusy(false);
    }
  };

  return (
    <div className={css.stack}>
      <h1>{strings.scan.title}</h1>
      {banner && <ErrorBanner message={banner} onRetry={() => void submit()} />}
      {from && prev.isLoading && <p role="status">{strings.scan.rescanLoading}</p>}
      <div className={css.columns}>
        <ResumeCard
          form={form}
          update={update}
          disabled={busy}
          maxBytes={limits.max_upload_bytes}
          maxChars={limits.max_text_chars}
          error={resumeError}
          onError={setResumeError}
        />
        <JobCard
          form={form}
          update={(p) => {
            setJobError(null);
            update(p);
          }}
          disabled={busy}
          minChars={limits.min_job_text_chars}
          maxChars={limits.max_text_chars}
          error={jobError}
        />
      </div>
      <LlmNotice />
      <div className={css.bar}>
        <Button variant="primary" disabled={!canScan} busy={busy} onClick={() => void submit()}>
          {busy ? strings.scan.scanning : strings.scan.scanButton}
        </Button>
      </div>
    </div>
  );
}
