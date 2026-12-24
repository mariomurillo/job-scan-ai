import { useEffect, useState } from "react";

export type ScanForm = {
  resumeMode: "upload" | "paste" | "saved";
  resumeId: string | null;
  resumeText: string;
  jobText: string;
  jobTitle: string;
  company: string;
  parentScanId: string | null;
};

export const DRAFT_KEY = "resumatch.scanDraft";
export const MIN_RESUME_CHARS = 200;

const EMPTY: ScanForm = {
  resumeMode: "upload",
  resumeId: null,
  resumeText: "",
  jobText: "",
  jobTitle: "",
  company: "",
  parentScanId: null,
};

function loadDraft(): ScanForm {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY);
    if (!raw) return EMPTY;
    const d = JSON.parse(raw) as Partial<ScanForm>;
    return {
      ...EMPTY,
      jobText: d.jobText ?? "",
      jobTitle: d.jobTitle ?? "",
      company: d.company ?? "",
      resumeText: d.resumeText ?? "",
    };
  } catch {
    return EMPTY;
  }
}

export function useScanForm() {
  const [form, setForm] = useState<ScanForm>(loadDraft);

  useEffect(() => {
    const { jobText, jobTitle, company, resumeText } = form;
    try {
      sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ jobText, jobTitle, company, resumeText }));
    } catch {
      /* storage unavailable */
    }
  }, [form.jobText, form.jobTitle, form.company, form.resumeText]);

  const update = (patch: Partial<ScanForm>) => setForm((f) => ({ ...f, ...patch }));
  return { form, update };
}

export function isResumeReady(f: ScanForm): boolean {
  if (f.resumeMode === "paste") return f.resumeText.length >= MIN_RESUME_CHARS;
  return f.resumeId !== null;
}
