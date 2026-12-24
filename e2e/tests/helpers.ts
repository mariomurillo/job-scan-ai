import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page } from "@playwright/test";

const FIX = join(__dirname, "..", "fixtures");

export const fixturePath = (...p: string[]) => join(FIX, ...p);
export const readFixture = (...p: string[]) => readFileSync(fixturePath(...p), "utf8");

export const STRONG_RESUME = () => readFixture("strong_match_data_analyst", "resume.txt");
export const STRONG_JOB = () => readFixture("strong_match_data_analyst", "job.txt");

/** Fill the scan form with pasted resume + job text and submit. */
export async function scanPasted(page: Page, resume = STRONG_RESUME(), job = STRONG_JOB(), title = "") {
  await page.goto("/");
  await page.getByRole("tab", { name: "Paste text" }).click();
  await page.getByLabel("Resume text").fill(resume);
  await page.getByLabel("Job description text").fill(job);
  if (title) await page.getByLabel("Job title (optional)").fill(title);
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
}

/** Read the match rate from the gauge. */
export async function gaugeValue(page: Page): Promise<number> {
  const label = await page.getByRole("img", { name: /Match rate \d+ percent/ }).getAttribute("aria-label");
  const m = /(\d+)/.exec(label ?? "");
  expect(m).not.toBeNull();
  return Number(m![1]);
}

// ---- Fake LLM provider (e2e/fake-provider/server.mjs) ----
export const FAKE_PORT = process.env.FAKE_LLM_PORT ?? "8791";
export const FAKE_BASE = `http://127.0.0.1:${FAKE_PORT}`;
export const FAKE_KEY = "e2e-good-key-0001";

export async function fakeCalls(): Promise<{ count: number; last: unknown }> {
  const r = await fetch(`${FAKE_BASE}/__calls`);
  return (await r.json()) as { count: number; last: unknown };
}

/** Change non-secret LLM settings through the real API (the key is already in the backend env). */
export async function putLlm(page: Page, body: Record<string, unknown>) {
  const r = await page.request.put("/api/v1/settings/llm", { data: body });
  expect(r.ok(), await r.text()).toBe(true);
}

export const useFake = (page: Page, model = "e2e-model") =>
  putLlm(page, {
    provider: "openai_compatible",
    base_url: `${FAKE_BASE}/v1`,
    model,
  });
