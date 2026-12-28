import { http, HttpResponse } from "msw";
import type { ResumeOut, ScanCreate, ScanReport, ScanSummary } from "../api/types";
import { sampleReport, sampleResumes } from "./fixtures";
import { resetRewriteMock, rewriteHandlers } from "./rewriteHandlers";
import { llmSettingsHandlers, mockLlmMeta, resetLlmMock } from "./llmSettings";

const B = "/api/v1";
const err = (status: number, code: string, message: string, field?: string) =>
  HttpResponse.json({ error: { code, message, ...(field ? { field } : {}) } }, { status });

let resumes: ResumeOut[] = [...sampleResumes];
let scans: ScanReport[] = [sampleReport];

export function resetMockState() {
  resumes = [...sampleResumes];
  scans = [sampleReport];
  resetLlmMock();
  resetRewriteMock();
}

const summary = (s: ScanReport): ScanSummary => ({
  id: s.id,
  created_at: s.created_at,
  job_title: s.job_title,
  company: s.company,
  match_rate: s.match_rate,
  band: s.band,
  status: s.status,
  resume_id: s.resume_id,
  resume_name: resumes.find((r) => r.id === s.resume_id)?.name ?? "resume",
  parent_scan_id: s.parent_scan_id,
});

export const handlers = [
  ...llmSettingsHandlers,
  ...rewriteHandlers,
  http.get(`${B}/health`, () => HttpResponse.json({ status: "ok" })),
  http.get(`${B}/meta`, () =>
    HttpResponse.json({
      engine_version: "1.1.0",
      taxonomy_version: "2026.12-1",
      limits: { max_upload_bytes: 5 * 1024 * 1024, max_text_chars: 50000, min_job_text_chars: 100 },
      llm: mockLlmMeta(),
    }),
  ),
  http.get(`${B}/resumes`, () => HttpResponse.json({ items: resumes })),
  http.post(`${B}/resumes`, async ({ request }) => {
    const clone = request.clone();
    let fileName: string | null = null;
    let text: string | null = null;
    let pastedName = "Pasted resume";
    try {
      const form = await request.formData();
      const file = form.get("file");
      const rawText = form.get("text");
      if (file !== null && typeof file !== "string") {
        fileName = file.name;
      } else if (typeof rawText === "string") {
        text = rawText;
        pastedName = (form.get("name") as string) || "Pasted resume";
      }
    } catch {
      // Fallback for jsdom File + Node 20+ Undici multipartFormDataParser mismatch.
      const raw = await clone.text();
      const fm = /name="file";\s*filename="([^"]+)"/.exec(raw);
      if (fm) {
        fileName = fm[1]!;
      } else {
        const tm = /name="text"\r?\n\r?\n([\s\S]*?)\r?\n--/.exec(raw);
        if (tm) text = tm[1]!;
      }
    }
    let r: ResumeOut;
    if (fileName !== null) {
      r = {
        id: `res-${resumes.length + 1}`,
        created_at: new Date().toISOString(),
        name: fileName,
        source_type: fileName.toLowerCase().endsWith(".docx") ? "docx" : "pdf",
        word_count: 600,
        page_count: 2,
        warnings: [],
      };
    } else if (text !== null) {
      if (text.length < 200) return err(422, "empty_document", "Resume text is too short.", "resume_text");
      r = {
        id: `res-${resumes.length + 1}`,
        created_at: new Date().toISOString(),
        name: pastedName,
        source_type: "text",
        word_count: text.split(/\s+/).filter(Boolean).length,
        page_count: null,
        warnings: [],
      };
    } else return err(422, "validation_error", "Provide a file or text.", "resume_file");
    resumes = [r, ...resumes];
    return HttpResponse.json(r, { status: 201 });
  }),
  http.delete(`${B}/resumes/:id`, ({ params }) => {
    resumes = resumes.filter((r) => r.id !== params.id);
    return new HttpResponse(null, { status: 204 });
  }),
  http.post(`${B}/scans`, async ({ request }) => {
    const body = (await request.json()) as ScanCreate;
    if (!resumes.some((r) => r.id === body.resume_id)) return err(404, "not_found", "Resume not found.");
    if (body.job_text.length < 100) return err(422, "job_text_too_short", "Job text too short.", "job_text");
    const s: ScanReport = {
      ...sampleReport,
      id: `scan-${scans.length + 1}`,
      created_at: new Date().toISOString(),
      resume_id: body.resume_id,
      parent_scan_id: body.parent_scan_id ?? null,
      job_title: body.job_title ?? null,
      company: body.company ?? null,
      job_text: body.job_text,
    };
    scans = [s, ...scans];
    return HttpResponse.json(s, { status: 201 });
  }),
  http.get(`${B}/scans`, () => HttpResponse.json({ items: scans.map(summary), total: scans.length })),
  http.get(`${B}/scans/:id`, ({ params }) => {
    const s = scans.find((x) => x.id === params.id);
    return s ? HttpResponse.json(s) : err(404, "not_found", "Scan not found.");
  }),
  http.patch(`${B}/scans/:id`, async ({ params, request }) => {
    const patch = (await request.json()) as Partial<ScanReport>;
    const i = scans.findIndex((x) => x.id === params.id);
    if (i < 0) return err(404, "not_found", "Scan not found.");
    scans[i] = { ...scans[i]!, ...patch } as ScanReport;
    if (patch.excluded_skills) {
      const ex = patch.excluded_skills;
      const skills = scans[i]!.skills.map((k) => ({ ...k, excluded: ex.includes(k.canonical) }));
      const active = skills.filter((k) => !k.excluded);
      const rate = active.length ? Math.round((100 * active.reduce((a, k) => a + k.credit, 0)) / active.length) : 0;
      scans[i] = { ...scans[i]!, skills, match_rate: rate, band: rate >= 75 ? "high" : rate >= 50 ? "medium" : "low" };
    }
    return HttpResponse.json(scans[i]);
  }),
  http.delete(`${B}/scans/:id`, ({ params }) => {
    scans = scans.filter((x) => x.id !== params.id);
    return new HttpResponse(null, { status: 204 });
  }),
];
