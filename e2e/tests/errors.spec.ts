import { expect, test } from "@playwright/test";

test("a text file renamed to .pdf is rejected as unsupported", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles({
    name: "fake.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("this is plain text, not a pdf ".repeat(20)),
  });
  await expect(page.getByText("Unsupported file type. Upload a PDF or DOCX.")).toBeVisible();
});

test("a 20-character job description keeps Scan disabled", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Job description text").fill("short job description");
  await expect(page.getByRole("button", { name: "Scan", exact: true })).toBeDisabled();
});

test("unknown scan id shows not found", async ({ page }) => {
  await page.goto("/scans/does-not-exist");
  await expect(page.getByText("Scan not found")).toBeVisible();
});
