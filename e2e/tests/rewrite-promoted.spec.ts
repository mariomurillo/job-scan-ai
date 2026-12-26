import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { scanPasted } from "./helpers";
import { JOB_JAVA, STR, acceptAll, addFact, downloaded, generate, openFactForm, rc, zipEntry } from "./rewrite-helpers";

const STMT = "Provisioned cloud infrastructure with Terraform for the platform team.";

test("a current job under 'Additional Information' is promoted, can take a skill and is exported once", async ({ page }) => {
  await scanPasted(page, rc("promoted_title_case.txt"), JOB_JAVA());
  await generate(page);
  await expect(page.getByTestId("trust-note-experience_promoted")).toBeVisible();

  const dlg = await openFactForm(page, "Terraform");
  await dlg.getByLabel(STR.where).check();
  const options = dlg.locator('input[name="entry"]');
  await expect(options).toHaveCount(3);
  await expect(dlg.getByText(/Globex Inc/)).toBeVisible();
  await options.nth(2).check();
  await dlg.getByLabel(STR.statement).fill(STMT);
  await dlg.getByLabel(STR.attest).check();
  await dlg.getByRole("button", { name: STR.submit }).click();
  await expect(page.getByRole("region", { name: "Added by you" })).toContainText(/terraform/i);

  await acceptAll(page);
  const docx = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  const text = zipEntry(docx, "word/document.xml").replace(/<\/w:p>/g, "\n").replace(/<[^>]+>/g, "");
  expect(text.split(STMT).length - 1).toBe(1);
  expect(text.split("Globex Inc").length - 1).toBe(1);
  expect(text.indexOf("Lumen Works")).toBeLessThan(text.indexOf("Globex Inc"));
  expect(text.indexOf("Globex Inc")).toBeLessThan(text.indexOf(STMT));

  const rid = page.url().split("/").pop();
  const res = await page.request.post(`/api/v1/rewrites/${rid}/export?format=txt`);
  expect(res.status()).toBe(200);
  const plain = await res.text();
  expect(plain.split(STMT).length - 1).toBe(1);
  expect(plain.split("Globex Inc").length - 1).toBe(1);
});

test("review page with the promoted-job notice has no serious a11y violations", async ({ page }) => {
  await scanPasted(page, rc("promoted_title_case.txt"), JOB_JAVA());
  await generate(page);
  await expect(page.getByTestId("trust-note-experience_promoted")).toBeVisible();
  const res = await new AxeBuilder({ page }).analyze();
  const bad = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad.map((v) => v.id)).toEqual([]);
});
