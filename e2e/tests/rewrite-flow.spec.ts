import { expect, test } from "@playwright/test";
import { scanPasted } from "./helpers";
import { JOB_JAVA, acceptAll, downloaded, generate, openBlockedExplanation, openGenerate, rc, scanUploaded, zipEntry } from "./rewrite-helpers";

const docText = (xml: string) => xml.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

test("sidebar PDF: promise, provenance, blocked export, DOCX, PDF, re-scan lineage", async ({ page }) => {
  await scanUploaded(page, "pdf_sidebar_right", JOB_JAVA());
  await generate(page);
  await expect(page.getByRole("region", { name: "Score estimate" })).toContainText("our own estimate");

  // Clicking a phrase of the tailored resume highlights its origin in the original.
  const bullet = page.getByRole("button", { name: /Built services with Spring Boot/ }).first();
  await bullet.click();
  await expect(page.locator('[data-highlighted="true"]').first()).toBeVisible();

  const docx = page.getByRole("button", { name: "Download DOCX" });
  await expect(docx).toBeDisabled();
  await acceptAll(page);
  await expect(docx).toBeEnabled();
  const buf = await downloaded(page, () => docx.click());
  expect(buf.subarray(0, 2).toString()).toBe("PK");
  expect(zipEntry(buf, "word/document.xml")).toContain("Orbit Systems");

  const pdf = page.getByRole("button", { name: "PDF" });
  if (await pdf.isEnabled()) {
    const p = await downloaded(page, () => pdf.click());
    expect(p.subarray(0, 4).toString()).toBe("%PDF");
    expect(p.toString("latin1")).toMatch(/MediaBox\s*\[\s*0\s+0\s+595\.\d+\s+841\.\d+\s*\]/);
  }

  const scanUrl = page.url();
  await page.getByRole("button", { name: "Save and re-scan" }).click();
  const dlg = page.getByRole("dialog");
  if (await dlg.count()) await dlg.getByRole("button", { name: "Confirm and continue" }).click();
  await page.waitForURL(/\/scans\/[0-9a-f-]{36}$/);
  expect(page.url()).not.toBe(scanUrl);
  await page.goto("/history");
  await expect(page.locator("tbody tr").nth(1)).toBeVisible();
});

test("an unstructured resume is blocked on the start screen", async ({ page }) => {
  await scanPasted(page, rc("blocked_unstructured.txt"), JOB_JAVA());
  await openBlockedExplanation(page);
  await expect(page.getByText("We can't safely rebuild this resume")).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate", exact: true })).toHaveCount(0);
});

test("a Spanish resume is blocked with the language reason", async ({ page }) => {
  await scanPasted(page, rc("blocked_spanish.txt"), JOB_JAVA());
  await openBlockedExplanation(page);
  await expect(page.getByText("We can't safely rebuild this resume")).toBeVisible();
  await expect(page.getByText(/only available for resumes written in English/)).toBeVisible();
});

test("implied Java: chain shown, rejecting moves it to gaps and out of the DOCX, accepting writes it", async ({ page }) => {
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  const scanUrl = page.url();
  await generate(page);
  const card = page.locator('li[data-implied="java"]');
  await expect(card).toContainText("Spring Boot");
  await expect(card).toContainText("Java");
  await card.getByRole("button", { name: "Reject" }).click();
  await expect(page.locator('li[data-gap="java"]')).toBeVisible();
  await acceptAll(page);
  const noJava = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  expect(docText(zipEntry(noJava, "word/document.xml"))).not.toMatch(/\bJava\b/);

  // A fresh draft proposes it again; this time accept it.
  await page.goto(scanUrl);
  await generate(page);
  const again = page.locator('li[data-implied="java"]');
  await again.getByRole("button", { name: "Accept" }).click();
  await expect(again).toContainText("Accepted");
  await acceptAll(page);
  const withJava = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  expect(docText(zipEntry(withJava, "word/document.xml"))).toMatch(/\bJava\b/);
});
