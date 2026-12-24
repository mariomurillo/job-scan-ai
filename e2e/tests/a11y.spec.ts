import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { scanPasted } from "./helpers";
import { JOB_JAVA, generate, openBlockedExplanation, openGenerate, rc } from "./rewrite-helpers";

async function seriousViolations(page: Page) {
  const r = await new AxeBuilder({ page }).analyze();
  return r.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => ({ id: v.id, targets: v.nodes.map((n) => n.target.join(" ")) }));
}

test("scan, report and history pages have no serious a11y violations", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("tab", { name: "Paste text" }).waitFor();
  expect(await seriousViolations(page), "ScanPage").toEqual([]);

  await scanPasted(page);
  await expect(page.getByRole("img", { name: /Match rate/ })).toBeVisible();
  expect(await seriousViolations(page), "ReportPage").toEqual([]);

  await page.goto("/history");
  await expect(page.locator("tbody tr").first()).toBeVisible();
  expect(await seriousViolations(page), "HistoryPage").toEqual([]);

  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page.getByLabel("OpenAI-compatible").check();
  await expect(page.getByRole("button", { name: "Test connection" })).toBeVisible();
  expect(await seriousViolations(page), "SettingsPage").toEqual([]);
});

test("rewrite start, blocker, review and fact form have no serious a11y violations", async ({ page }) => {
  await scanPasted(page, rc("blocked_unstructured.txt"), JOB_JAVA());
  await openBlockedExplanation(page);
  await expect(page.getByText("We can't safely rebuild this resume")).toBeVisible();
  expect(await seriousViolations(page), "TrustBlocker").toEqual([]);

  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  await openGenerate(page);
  await expect(page.getByRole("button", { name: "Generate", exact: true })).toBeVisible();
  expect(await seriousViolations(page), "RewriteStart").toEqual([]);
  await page.goBack();
  await generate(page);
  expect(await seriousViolations(page), "RewriteReview").toEqual([]);
  await page.getByRole("button", { name: "I have this experience: Terraform" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  expect(await seriousViolations(page), "UserFactForm").toEqual([]);
});
