import { expect, test } from "@playwright/test";
import { gaugeValue, scanPasted } from "./helpers";

test("exclude and restore a missing skill, persisted across reload", async ({ page }) => {
  await scanPasted(page);
  const before = await gaugeValue(page);
  const row = page.locator('tr[data-skill="snowflake"]');
  await expect(row).toBeVisible();

  await page.getByRole("button", { name: "Exclude Snowflake" }).click();
  await expect(row).toHaveCSS("text-decoration-line", "line-through");
  await expect.poll(() => gaugeValue(page)).toBeGreaterThanOrEqual(before);
  const after = await gaugeValue(page);

  await page.reload();
  await expect(page.locator('tr[data-skill="snowflake"]')).toHaveCSS("text-decoration-line", "line-through");
  expect(await gaugeValue(page)).toBe(after);

  await page.getByRole("button", { name: "Restore Snowflake" }).click();
  await expect.poll(() => gaugeValue(page)).toBe(before);
});

test("context drawer highlights occurrences of a matched skill", async ({ page }) => {
  await scanPasted(page);
  await page.locator('tr[data-skill="sql"] button').first().click();
  const dialog = page.getByRole("dialog", { name: /Context for/ });
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("mark").first()).toBeVisible();
});
