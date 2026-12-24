import { request } from "./client";
import type { ResumeOut } from "./types";

export function uploadResumeFile(file: File): Promise<ResumeOut> {
  const form = new FormData();
  form.append("file", file);
  return request<ResumeOut>("/resumes", { method: "POST", body: form });
}

export function createResumeText(text: string, name?: string): Promise<ResumeOut> {
  const form = new FormData();
  form.append("text", text);
  if (name) form.append("name", name);
  return request<ResumeOut>("/resumes", { method: "POST", body: form });
}

export async function listResumes(): Promise<ResumeOut[]> {
  const res = await request<{ items: ResumeOut[] }>("/resumes");
  return res.items;
}

export function deleteResume(id: string): Promise<void> {
  return request<void>(`/resumes/${encodeURIComponent(id)}`, { method: "DELETE" });
}
