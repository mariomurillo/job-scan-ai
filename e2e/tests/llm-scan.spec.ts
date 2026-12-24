import { expect, test } from "@playwright/test";
import { FAKE_KEY, STRONG_JOB, STRONG_RESUME, fakeCalls, putLlm, scanPasted, useFake } from "./helpers";

test.skip(!!process.env.E2E_BASE_URL, "needs the fake provider and a backend started by Playwright");
test.describe.configure({ mode: "serial" });

const JOB = () => `${STRONG_JOB()}\nExperience with dbt for data modeling is a plus.\n`;

test.afterAll(async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL });
  await ctx.request.put("/api/v1/settings/llm", { data: { provider: "none" } });
  await ctx.close();
});

test("AI-assisted scan shows the badge, the LLM skill, and exclusion makes no extra call", async ({ page }) => {
  await useFake(page);
  const before = (await fakeCalls()).count;
  await scanPasted(page, STRONG_RESUME(), JOB());
  await expect(page.getByText(/AI-assisted/).first()).toBeVisible();
  const row = page.locator('tr[data-skill="dbt"]');
  await expect(row).toBeVisible();
  const after = await fakeCalls();
  expect(after.count).toBe(before + 1);

  // Only the job description is sent: nothing from the resume, no key in the body.
  const sent = JSON.stringify(after.last);
  expect(sent).toContain("dbt");
  expect(sent).not.toContain("maria.lopez@example.com");
  expect(sent).not.toContain("Maria Lopez");
  expect(sent).not.toContain(FAKE_KEY);

  await page.getByRole("button", { name: /Exclude dbt/i }).click();
  await expect(row).toHaveCSS("text-decoration-line", "line-through");
  expect((await fakeCalls()).count).toBe(before + 1);
  expect(await page.content()).not.toContain(FAKE_KEY);
});

test("a slow provider ends with the unavailable notice", async ({ page }) => {
  test.setTimeout(60_000);
  await useFake(page, "slow");
  await scanPasted(page, STRONG_RESUME(), JOB());
  await expect(page.getByText(/AI skill extraction was unavailable/)).toBeVisible();
  await expect(page.getByText(/AI-assisted/)).toHaveCount(0);
});

test("turning it off gives a scan without the badge", async ({ page }) => {
  await putLlm(page, { provider: "none" });
  await scanPasted(page, STRONG_RESUME(), JOB());
  await expect(page.getByRole("img", { name: /Match rate/ })).toBeVisible();
  await expect(page.getByText(/AI-assisted/)).toHaveCount(0);
});
