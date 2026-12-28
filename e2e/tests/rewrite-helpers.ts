import { readFileSync } from "node:fs";
import { inflateRawSync } from "node:zlib";
import { expect, type Download, type Page } from "@playwright/test";
import { fixturePath, readFixture } from "./helpers";

export const rc = (name: string) => readFixture("rewrite_corpus", name);
export const JOB_JAVA = () => rc("job_backend_java.txt");

/** Read one entry of a zip (stored or deflated) without any dependency. */
export function zipEntry(buf: Buffer, name: string): string {
  let p = 0;
  while (p + 30 < buf.length && buf.readUInt32LE(p) === 0x04034b50) {
    const method = buf.readUInt16LE(p + 8);
    const csize = buf.readUInt32LE(p + 18);
    const nlen = buf.readUInt16LE(p + 26);
    const xlen = buf.readUInt16LE(p + 28);
    const fname = buf.toString("utf8", p + 30, p + 30 + nlen);
    const start = p + 30 + nlen + xlen;
    if (fname === name) {
      const raw = buf.subarray(start, start + csize);
      return (method === 8 ? inflateRawSync(raw) : raw).toString("utf8");
    }
    p = start + csize;
  }
  throw new Error(`zip entry not found: ${name}`);
}

export async function downloaded(page: Page, click: () => Promise<void>): Promise<Buffer> {
  const dlP = page.waitForEvent("download");
  await click();
  // The confirmation appears when implied skills or facts you added are in the draft.
  const ok = page.getByRole("dialog").getByRole("button", { name: "Confirm and continue" });
  if (await ok.waitFor({ state: "visible", timeout: 2000 }).then(() => true, () => false)) {
    await ok.click();
  }
  const dl = await dlP;
  return readFileSync((await (dl as Download).path()) as string);
}

export async function scanUploaded(page: Page, fixture: string, job: string) {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(fixturePath(fixture, "resume.pdf"));
  await expect(page.getByText(/resume\.pdf/)).toBeVisible();
  await page.getByLabel("Job description text").fill(job);
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
}

export async function openGenerate(page: Page) {
  await page.getByRole("link", { name: "Generate improved CV" }).click();
}

export async function generate(page: Page) {
  await openGenerate(page);
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Review your improved CV" })).toBeVisible();
}

/** Decide every pending change and implied skill so export unlocks. */
export async function acceptAll(page: Page) {
  const btn = page.getByRole("button", { name: "Accept all", exact: true });
  if (await btn.isEnabled()) await btn.click();
  await page.waitForLoadState("networkidle");
  const implied = page.getByRole("button", { name: /Accept all implied/ });
  if (await implied.isVisible()) {
    page.once("dialog", (d) => void d.accept());
    await Promise.all([
      page.waitForResponse((response) =>
        response.request().method() === "PATCH" &&
        /\/api\/v1\/rewrites\/[^/]+$/.test(new URL(response.url()).pathname) &&
        response.ok(),
      ),
      implied.click(),
    ]);
  }
  await expect(page.getByRole("button", { name: "Download DOCX" })).toBeEnabled();
}

export async function openBlockedExplanation(page: Page) {
  await page.getByRole("link", { name: "An improved CV is not available for this scan." }).click();
}

export const STR = {
  where: "As a new bullet in that experience",
  statement: /What did you do with it\?/,
  attest: /I confirm this is true/,
  submit: "Add to my CV",
};

/** Open the "I have used this" dialog of one missing skill. */
export async function openFactForm(page: Page, skill: string) {
  await page.getByRole("button", { name: `I have used this: ${skill}` }).click();
  return page.getByRole("dialog", { name: new RegExp(`Add "${skill}"`) });
}

/** Pick the n-th experience of the dialog (checkbox or radio) without relying on its label. */
export async function pickEntry(dlg: ReturnType<Page["getByRole"]>, n = 0) {
  await dlg.locator('input[name="entry"]').nth(n).check();
}

/** Fill and submit the form. `bullet` sends the statement as a new bullet. */
export async function addFact(
  dlg: ReturnType<Page["getByRole"]>,
  opts: { bullet?: string; entries?: number[] } = {},
) {
  if (opts.bullet) await dlg.getByLabel(STR.where).check();
  for (const n of opts.entries ?? [0]) await pickEntry(dlg, n);
  if (opts.bullet) await dlg.getByLabel(STR.statement).fill(opts.bullet);
  await dlg.getByLabel(STR.attest).check();
  await dlg.getByRole("button", { name: STR.submit }).click();
}
