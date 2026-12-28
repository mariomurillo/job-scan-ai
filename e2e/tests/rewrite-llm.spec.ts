import { expect, test } from "@playwright/test";
import { fakeCalls, putLlm, scanPasted, useFake } from "./helpers";
import { JOB_JAVA, generate, openGenerate, rc } from "./rewrite-helpers";

test.skip(!!process.env.E2E_BASE_URL, "needs the fake provider and a backend started by Playwright");
test.describe.configure({ mode: "serial" });

test.afterAll(async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL });
  await ctx.request.put("/api/v1/settings/llm", { data: { provider: "none" } });
  await ctx.close();
});

test("without the AI option the provider is never called for the rewrite", async ({ page }) => {
  await useFake(page, "rewrite-evil");
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  const before = (await fakeCalls()).count;
  await openGenerate(page);
  await page.getByLabel(/Improve the wording with AI/).uncheck();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Review your improved CV" })).toBeVisible();
  expect((await fakeCalls()).count).toBe(before);
});

test("with AI wording: the body holds no identity and an invented edit never shows", async ({ page }) => {
  await useFake(page, "rewrite-evil");
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  const before = (await fakeCalls()).count;
  await openGenerate(page);
  await page.getByLabel(/Improve the wording with AI/).check();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Review your improved CV" })).toBeVisible();
  const after = await fakeCalls();
  expect(after.count).toBeGreaterThan(before);
  const sent = JSON.stringify(after.last);
  for (const s of ["morgan.vale", "Morgan", "Vale", "Orbit Systems", "Lumen Works", "555", "Denver", "Riverside"]) {
    expect(sent).not.toContain(s);
  }
  await expect(page.getByText(/AI suggestion.* discarded/)).toBeVisible();
  const body = await page.locator("body").innerText();
  expect(body).not.toMatch(/90% savings|expert in Terraform/);
  await putLlm(page, { provider: "none" });
});
