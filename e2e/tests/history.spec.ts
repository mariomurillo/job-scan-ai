import { expect, test } from "@playwright/test";
import { scanPasted } from "./helpers";

test("history lists scans, persists status, rescans and deletes", async ({ page, request }) => {
  // start from a clean slate so the row counts are deterministic
  const list = await (await request.get("/api/v1/scans?limit=100")).json();
  for (const s of list.items) await request.delete(`/api/v1/scans/${s.id}`);

  await scanPasted(page, undefined, undefined, "Analyst One");
  await scanPasted(page, undefined, undefined, "Analyst Two");

  await page.goto("/history");
  const rows = page.locator("tbody tr");
  await expect(rows).toHaveCount(2);

  const status = page.getByLabel("Status for Analyst Two");
  await status.selectOption({ label: "Applied" });
  await page.reload();
  await expect(page.getByLabel("Status for Analyst Two")).toHaveValue("applied");

  await rows.filter({ hasText: "Analyst Two" }).getByRole("link", { name: "Rescan" }).click();
  await expect(page.getByLabel("Job description text")).not.toHaveValue("");

  await page.goto("/history");
  await page.getByRole("button", { name: "Delete Analyst One" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(rows).toHaveCount(1);
});
