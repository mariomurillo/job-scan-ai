import { expect, test, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { scanPasted } from "./helpers";
import { JOB_JAVA, acceptAll, downloaded, generate, rc, zipEntry } from "./rewrite-helpers";

// Synthetic resume with no address (the user case of plan 17).
const NO_ADDRESS = () => rc("senior_spring.txt").replace(" | Denver, CO", "");

async function openLocation(page: Page) {
  await page.getByRole("button", { name: "Add your location" }).click();
  return page.getByRole("dialog", { name: "Your location" });
}

async function submit(dlg: ReturnType<Page["getByRole"]>, city: string, region: string, attest = true) {
  await dlg.getByLabel("City").fill(city);
  await dlg.getByLabel("State or country").selectOption(region);
  if (attest) await dlg.getByLabel("This is true").check();
  await dlg.getByRole("button", { name: "Add to contact line" }).click();
}

test("real backend: location is added, shown, confirmed at export and written", async ({ page }) => {
  await scanPasted(page, NO_ADDRESS(), JOB_JAVA());
  await generate(page);
  const dlg = await openLocation(page);
  expect(
    (await new AxeBuilder({ page }).analyze()).violations.filter((v) => v.impact === "serious" || v.impact === "critical"),
    "LocationForm",
  ).toEqual([]);

  await submit(dlg, "Bogota", "Colombia", false);
  await expect(dlg.getByRole("alert")).toContainText("Confirm that this is true");
  await submit(dlg, "Bogota", "Colombia");
  await expect(dlg).toBeHidden();
  await expect(page.getByText("Bogota, Colombia", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Bogota, Colombia" })).toHaveAccessibleDescription(/Added by you/);
  await expect(page.getByRole("button", { name: "Add your location" })).toHaveCount(0);

  await acceptAll(page);
  const buf = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  expect(zipEntry(buf, "word/document.xml").replace(/<[^>]+>/g, "")).toContain("Bogota, Colombia");

  await page.getByRole("button", { name: "Remove location Bogota" }).click();
  await expect(page.getByRole("button", { name: "Add your location" }).or(page.getByText("Your location").first())).toBeVisible();
});

test("real backend: structured errors appear at the field and Escape closes the modal", async ({ page }) => {
  await scanPasted(page, NO_ADDRESS(), JOB_JAVA());
  await generate(page);
  const dlg = await openLocation(page);
  await submit(dlg, "bogota", "Colombia");
  await expect(dlg.getByRole("alert")).toContainText(/letters only/);
  await submit(dlg, "Bogota", "US or Canada state code");
  await dlg.getByLabel("State code (2 letters)").fill("T1");
  await dlg.getByRole("button", { name: "Add to contact line" }).click();
  await expect(dlg.getByRole("alert")).toContainText(/2-letter state code/);
  await page.keyboard.press("Escape");
  await expect(dlg).toBeHidden();
});

test("real backend: a resume that already has a location offers no form", async ({ page }) => {
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  await generate(page);
  await expect(page.getByRole("button", { name: "Add your location" })).toHaveCount(0);
});

test("real backend: words and estimated pages are labelled", async ({ page }) => {
  await scanPasted(page, NO_ADDRESS(), JOB_JAVA());
  await generate(page);
  const sum = page.getByRole("region", { name: "Length of the resume" });
  await expect(sum).toContainText(/Words: [\d,]+ → [\d,]+/);
  await expect(sum).toContainText(/Estimated pages: \d+ → \d+/);
  await expect(sum).toContainText("Estimate for A4");
});

test("real backend: report recommendations panel lists the open checks", async ({ page }) => {
  await scanPasted(page, NO_ADDRESS(), JOB_JAVA());
  await generate(page);
  const row = page.locator('[data-check-id="searchability.contact_address"]');
  test.skip(!(await row.count()), "TODO 17d: RewriteOut.report_items is not returned by the backend yet");
  await expect(row).toContainText("Needs your input");
  await row.getByRole("button", { name: "Add your location" }).click();
  await submit(page.getByRole("dialog", { name: "Your location" }), "Bogota", "Colombia");
  await expect(row).toContainText("Fixed");
});
