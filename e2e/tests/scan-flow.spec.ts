import { expect, test } from "@playwright/test";
import { fixturePath, gaugeValue, readFixture, scanPasted } from "./helpers";

test("pasted resume and job produce a strong report", async ({ page }) => {
  await scanPasted(page);
  await expect(page).toHaveURL(/\/scans\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("img", { name: /Match rate/ })).toBeVisible();
  expect(await gaugeValue(page)).toBeGreaterThanOrEqual(75);
});

test("uploaded PDF produces a report", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(fixturePath("pdf_two_columns_table", "resume.pdf"));
  await expect(page.getByText(/resume\.pdf/)).toBeVisible();
  const job = readFixture("pdf_two_columns_table", "job.txt");
  await page.getByLabel("Job description text").fill(job);
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
  expect(await gaugeValue(page)).toBeGreaterThan(0);
});
