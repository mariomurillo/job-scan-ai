import { expect, test } from "@playwright/test";
import { scanPasted, useFake, putLlm } from "./helpers";
import { STR, acceptAll, addFact, downloaded, generate, openFactForm, pickEntry, rc, zipEntry } from "./rewrite-helpers";

test.skip(!!process.env.E2E_BASE_URL, "needs the fake provider and a backend started by Playwright");
test.describe.configure({ mode: "serial" });

const BULLET = "Tuned JPA/Hibernate mappings for the ordering service.";
const gap = (page: import("@playwright/test").Page, s: string) => page.locator(`li[data-gap="${s}"]`);

test.afterAll(async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL });
  await ctx.request.put("/api/v1/settings/llm", { data: { provider: "none" } });
  await ctx.close();
});

test("AI-extracted skills are confirmable with an experience; traps are not", async ({ page }) => {
  await useFake(page);
  await scanPasted(page, rc("senior_spring.txt"), rc("job_ai_skills.txt"));
  await generate(page);
  const panel = page.locator("#missing-skills");
  await expect(panel).toContainText("Missing skills you may have");
  await expect(panel).toContainText("0 of 10 added");
  for (const s of ["JPA/Hibernate", "query optimization", "schema design"]) {
    await expect(page.getByRole("button", { name: `I have used this: ${s}` })).toBeVisible();
  }
  for (const trap of ["5+ years", "Senior level", "MBA", "Zorblax"]) {
    await expect(page.getByRole("button", { name: new RegExp(`I have used this: .*${trap}`, "i") })).toHaveCount(0);
  }
  // `other` keywords never have a button.
  await expect(panel.locator('[id^="missing-other"]')).toHaveCount(0);

  // Soft skill: only as a bullet (no skills-list option).
  const soft = await openFactForm(page, "code-quality practices");
  await expect(soft.getByLabel("In the skills list")).toHaveCount(0);
  await expect(soft.getByText(/only be added as a bullet/)).toBeVisible();
  await soft.getByRole("button", { name: "Cancel" }).click();

  // No experience: message by the entries, text kept.
  const dlg = await openFactForm(page, "JPA/Hibernate");
  await dlg.getByLabel(STR.where).check();
  await dlg.getByLabel(STR.statement).fill(BULLET);
  await dlg.getByLabel(STR.attest).check();
  await dlg.getByRole("button", { name: STR.submit }).click();
  await expect(dlg.locator("#err-entry")).toBeVisible();
  await expect(dlg.getByLabel(STR.statement)).toHaveValue(BULLET);
  await pickEntry(dlg, 0);
  await dlg.getByLabel(STR.attest).check();
  await dlg.getByRole("button", { name: STR.submit }).click();
  const list = page.getByRole("region", { name: "Added by you" });
  await expect(list).toContainText(BULLET);
  await expect(list).toContainText("Used at:");
  await expect(gap(page, "jpa")).toHaveCount(0);
  await expect(panel).toContainText("1 of 10 added");
  await expect(page.getByText("From your resume only").first()).toBeVisible();

  // Skills list with 2 experiences: experience labels never printed next to the skill.
  const q = await openFactForm(page, "query optimization");
  const n = await q.locator('input[name="entry"]').count();
  expect(n).toBeGreaterThanOrEqual(2);
  await addFact(q, { entries: [0, 1] });
  await expect(list).toContainText(/query optimization/i);

  await acceptAll(page);
  const buf = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  const text = zipEntry(buf, "word/document.xml").replace(/<[^>]+>/g, "");
  expect(text.split(BULLET).length - 1).toBe(1);
  expect(text.toLowerCase()).toContain("query optimization");
  expect(text).not.toMatch(/query optimization[^.]{0,40}Orbit Systems/i);

  // Removing a fact brings the gap back.
  await list.getByRole("button", { name: /Remove query optimization/i }).click();
  await expect(gap(page, "query optimization")).toBeVisible();
  await expect(panel).toContainText("1 of 10 added");
  await putLlm(page, { provider: "none" });
});
