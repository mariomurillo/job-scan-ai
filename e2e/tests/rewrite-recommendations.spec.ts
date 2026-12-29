import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { fakeCalls, putLlm, useFake } from "./helpers";
import { JOB_JAVA, acceptAll, downloaded, generate, scanUploaded, zipEntry } from "./rewrite-helpers";

// Synthetic 3-page PDF, about 1,200 words, no address (all data fictitious).
const LONG = "long_no_address";
const num = (s: string) => Number(s.replace(/,/g, ""));

async function lengths(page: Page) {
  const w = (await page.getByTestId("length-words").innerText()).match(/Words: ([\d,]+) \u2192 ([\d,]+)/)!;
  const p = (await page.getByTestId("length-pages").innerText()).match(/Estimated pages: (\d+) \u2192 (\d+)/)!;
  return { w0: num(w[1]), w1: num(w[2]), p0: Number(p[1]), p1: Number(p[2]) };
}

async function addLocation(page: Page) {
  await page.getByRole("button", { name: "Add your location" }).first().click();
  const dlg = page.getByRole("dialog", { name: "Your location" });
  await dlg.getByLabel("City").fill("Austin");
  await dlg.getByLabel("State or country").selectOption("US or Canada state code");
  await dlg.getByLabel("State code (2 letters)").fill("TX");
  await dlg.getByLabel("This is true").check();
  await dlg.getByRole("button", { name: "Add to contact line" }).click();
  await expect(dlg).toBeHidden();
}

test("scan shows the three warnings; the panel lists them and the full journey works", async ({ page }) => {
  await scanUploaded(page, LONG, JOB_JAVA());
  const body = page.locator("body");
  await expect(body).toContainText(/address/i);
  await expect(body).toContainText(/Word count/i);
  await expect(body).toContainText(/Page count/i);
  await page.getByRole("link", { name: "Generate improved CV" }).click();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);

  const status = (id: string) => page.locator(`[data-check-id="${id}"]`);
  await expect(status("searchability.contact_address")).toHaveAttribute("data-status", "needs_input");
  await expect(status("recruiter.word_count")).toHaveAttribute("data-status", "proposed");
  await expect(status("formatting.page_count")).toHaveAttribute("data-status", "proposed");
  const start = await lengths(page);
  expect(start.p0).toBe(3);
  expect(Math.abs(start.w1 - start.w0)).toBeLessThanOrEqual(5); // drops are not accepted yet

  await addLocation(page);
  await expect(status("searchability.contact_address")).toHaveAttribute("data-status", "fixed");
  await expect(page.getByText("Austin, TX", { exact: true }).first()).toBeVisible();

  await status("recruiter.word_count").getByRole("button", { name: /Show the changes/ }).click();
  await expect(page.locator('[data-highlighted="true"]').first()).toBeVisible();
  await acceptAll(page);
  await expect.poll(async () => (await lengths(page)).w1).toBeLessThan(start.w0);
  const done = await lengths(page);
  expect(done.p1).toBeLessThan(done.p0);
  await expect(page.getByRole("region", { name: "Length of the resume" })).toContainText("Estimate for A4");

  const dialogP = page.getByRole("button", { name: "Download DOCX" }).click();
  await expect(page.getByRole("dialog")).toContainText("Austin, TX");
  await page.getByRole("button", { name: "Go back" }).click();
  await dialogP;
  const buf = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  expect(zipEntry(buf, "word/document.xml").replace(/<[^>]+>/g, "")).toContain("Austin, TX");
  const txt = await downloaded(page, () => page.getByRole("button", { name: "Text", exact: true }).click());
  expect(txt.toString("utf8")).toContain("Austin, TX");
  const n = txt.toString("utf8").split(/\s+/).filter((w) => /\w/.test(w)).length;
  expect(Math.abs(n - done.w1)).toBeLessThanOrEqual(2); // the parser counts a few symbols differently

  await page.getByRole("button", { name: "Save and re-scan" }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
  const sid = page.url().split("/").pop();
  const rep = await (await page.request.get(`/api/v1/scans/${sid}`)).json();
  const addr = rep.checks.find((c: { id: string }) => c.id === "searchability.contact_address");
  expect(addr.status).toBe("pass");
  expect(rep.warnings).not.toContain("estimate_drift");
});

test("rejecting one proposed drop raises the word count", async ({ page }) => {
  await scanUploaded(page, LONG, JOB_JAVA());
  await page.getByRole("link", { name: "Generate improved CV" }).click();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  const drop = page.locator('[data-change-id^="c_drop_"]').first();
  await drop.getByRole("button", { name: "Accept" }).click();
  await expect
    .poll(async () => {
      const cur = await lengths(page);
      return cur.w1 < cur.w0;
    })
    .toBe(true);
  const mid = await lengths(page);
  expect(mid.w1).toBeLessThan(mid.w0);
  await drop.getByRole("button", { name: "Reject" }).click();
  await expect.poll(async () => (await lengths(page)).w1).toBeGreaterThan(mid.w1);
});

test("a11y: the panel and the open location form have no serious violations", async ({ page }) => {
  await scanUploaded(page, LONG, JOB_JAVA());
  await page.getByRole("link", { name: "Generate improved CV" }).click();
  await page.getByRole("button", { name: "Generate" }).click();
  await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
  await page.getByRole("button", { name: "Add your location" }).first().click();
  const r = await new AxeBuilder({ page }).analyze();
  const bad = r.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => ({ id: v.id, targets: v.nodes.map((n) => n.html.slice(0, 200)) }));
  expect(bad).toEqual([]);
});

test.describe("with the fake AI provider", () => {
  test.skip(!!process.env.E2E_BASE_URL, "needs the fake provider");
  test.afterAll(async ({ browser, baseURL }) => {
    const ctx = await browser.newContext({ baseURL });
    await ctx.request.put("/api/v1/settings/llm", { data: { provider: "none" } });
    await ctx.close();
  });

  test("the city never reaches the provider", async ({ page }) => {
    await useFake(page, "rewrite-evil");
    await scanUploaded(page, LONG, JOB_JAVA());
    await page.getByRole("link", { name: "Generate improved CV" }).click();
    await page.getByLabel(/Improve the wording with AI/).check();
    await page.getByRole("button", { name: "Generate" }).click();
    await page.waitForURL(/\/rewrites\/[0-9a-f-]{36}$/);
    await addLocation(page);
    const before = (await fakeCalls()).count;
    const id = page.url().split("/").pop();
    const r = await page.request.post(`/api/v1/rewrites/${id}/regenerate`, { data: {} });
    expect(r.ok()).toBe(true);
    const after = await fakeCalls();
    expect(after.count).toBe(before); // a regenerate sends nothing to the provider
    expect(JSON.stringify(after.last)).not.toContain("Austin");
    expect(JSON.stringify(after.last)).not.toContain("TX");
    await putLlm(page, { provider: "none" });
  });
});
