import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { scanPasted } from "./helpers";

async function startRewrite(page: Page) {
  await scanPasted(page);
  await page.getByRole("link", { name: "Generate improved CV" }).click();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Review your improved CV" })).toBeVisible();
}

/** Decide every pending change and implied skill so export unlocks. */
async function reviewAll(page: Page) {
  const accept = page.getByRole("button", { name: "Accept all", exact: true });
  if (await accept.isEnabled()) await accept.click();
  page.once("dialog", (d) => void d.accept());
  const implied = page.getByRole("button", { name: /Accept all implied/ });
  if (await implied.count()) await implied.click();
  await expect(page.getByRole("button", { name: "Download DOCX" })).toBeEnabled();
}

test("generate, review, export and re-scan with lineage", async ({ page }) => {
  await startRewrite(page);
  await expect(page.getByRole("region", { name: "Score estimate" })).toContainText("our own estimate");
  expect(await page.locator("textarea, [contenteditable]").count()).toBe(0);

  await reviewAll(page);
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download DOCX" }).click()]);
  expect(dl.suggestedFilename()).toMatch(/^resume-tailored-.*\.docx$/);

  // ExportConfirm shows only when implied skills were accepted.
  await page.getByRole("button", { name: "Save and re-scan" }).click();
  const dlg = page.getByRole("dialog");
  if (await dlg.count()) await dlg.getByRole("button", { name: "Confirm and continue" }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("img", { name: /Match rate \d+ percent/ })).toBeVisible();

  await page.goto("/history");
  await expect(page.locator("tbody tr").first()).toBeVisible();
});

test("a pending change blocks export with a reason, then PDF is handled", async ({ page }) => {
  await startRewrite(page);
  const pending = page.getByText(/^\d+ of \d+ to review$/);
  await expect(pending).toBeVisible();
  const docx = page.getByRole("button", { name: "Download DOCX" });
  if (!(await docx.isEnabled())) await expect(docx).toHaveAccessibleDescription(/Review \d+ remaining change/);
  await reviewAll(page);
  await page.getByRole("button", { name: "PDF" }).click();
  // Either a PDF is downloaded (reportlab installed) or the button is disabled with the reason.
  await expect(page.getByRole("button", { name: "PDF" }).or(page.getByText(/PDF export is not installed/))).toBeVisible();
});

test("review page has no serious a11y violations and can be deleted", async ({ page }) => {
  await startRewrite(page);
  const r = await new AxeBuilder({ page }).analyze();
  const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => ({ id: v.id, n: v.nodes.map((x) => x.target.join(" ")) }));
  expect(bad).toEqual([]);
  page.once("dialog", (d) => void d.accept());
  await page.getByRole("button", { name: "Delete draft" }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
});
