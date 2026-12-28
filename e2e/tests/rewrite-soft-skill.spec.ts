import { expect, test } from "@playwright/test";
import { fakeCalls, putLlm, scanPasted, useFake } from "./helpers";
import { acceptAll, generate, openFactForm, pickEntry, rc, STR } from "./rewrite-helpers";

test.skip(!!process.env.E2E_BASE_URL, "needs a local fake provider and isolated backend");

const NOTE = "Comuniqué y expliqué cambios de cada entrega al equipo";
const SUGGESTION = "Demonstrated communication skills by explaining release changes to the team before each release.";

test("reviews and attests an AI suggestion before saving a soft skill", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await useFake(page, "soft-skill-duplicate");
  try {
    const jd = rc("job_backend_java.txt") + "\nCommunication is required for this position.";
    await scanPasted(page, rc("senior_spring.txt"), jd);
    await generate(page);
    const dialog = await openFactForm(page, "Communication");
    await pickEntry(dialog);
    await dialog.getByLabel(STR.statement).fill(NOTE);
    await dialog.getByRole("button", { name: "Suggest wording with AI" }).click();
    await expect(dialog.getByLabel("What did you do that shows this skill?")).toHaveValue(NOTE);
    const callsBefore = (await fakeCalls()).count;
    await dialog.getByRole("button", { name: "Generate suggestion" }).click();
    await expect(dialog.getByText(SUGGESTION, { exact: true })).toBeVisible();
    expect((await fakeCalls()).count - callsBefore).toBe(2);
    await expect(dialog.getByLabel(STR.statement)).toHaveValue(NOTE);
    await dialog.getByRole("button", { name: "Use suggestion" }).click();
    await expect(dialog.getByLabel(STR.statement)).toHaveValue(SUGGESTION);
    await expect(dialog.getByLabel(STR.attest)).not.toBeChecked();
    await dialog.getByLabel(STR.attest).check();
    const submit = dialog.getByRole("button", { name: STR.submit });
    const box = await submit.boundingBox();
    expect(box?.y).toBeGreaterThanOrEqual(0);
    expect((box?.y ?? 640) + (box?.height ?? 1)).toBeLessThanOrEqual(640);
    await submit.click();
    await expect(page.getByRole("region", { name: "Added by you" })).toContainText(SUGGESTION);
    await acceptAll(page);
    const rid = page.url().split("/").at(-1);
    const exported = await page.request.post(`/api/v1/rewrites/${rid}/export?format=txt`);
    expect(exported.ok(), await exported.text()).toBe(true);
    expect((await exported.text()).split(SUGGESTION)).toHaveLength(2);
  } finally {
    await putLlm(page, { provider: "none" });
  }
});

test("previews and shares only redacted fragments from the selected experience", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await useFake(page);
  try {
    const resume = rc("senior_spring.txt").replace(
      "- Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users.",
      "- Explained release changes during weekly team reviews.",
    );
    const jd = rc("job_backend_java.txt") + "\nCommunication is required for this position.";
    await scanPasted(page, resume, jd);
    await generate(page);
    const dialog = await openFactForm(page, "Communication");
    await pickEntry(dialog);
    await dialog.getByRole("button", { name: "Suggest wording with AI" }).click();
    await dialog.getByLabel("What did you do that shows this skill?").fill(
      "Explained release changes to the team before each release. Notes by Morgan Vale (morgan.vale@example.com).",
    );
    await dialog.getByRole("radio", { name: /Include selected fragments/ }).check();
    const before = (await fakeCalls()).count;
    await dialog.getByRole("button", { name: /Preview what would be shared/ }).click();
    await expect(dialog.getByText("Redacted text for this request")).toBeVisible();
    const preview = dialog.getByLabel("Redacted text for this request");
    await expect(preview).toContainText("weekly team reviews");
    await expect(preview).not.toContainText("Orbit Systems");
    expect((await fakeCalls()).count).toBe(before);
    const generateSuggestion = dialog.getByRole("button", { name: "Generate suggestion" });
    await expect(generateSuggestion).toBeDisabled();
    await dialog.getByRole("checkbox", { name: /I reviewed this preview/ }).check();
    await generateSuggestion.click();
    await expect(dialog.getByText(SUGGESTION, { exact: true })).toBeVisible();
    const outbound = JSON.stringify((await fakeCalls()).last);
    expect(outbound).toContain("weekly team reviews");
    expect(outbound).not.toMatch(/Orbit Systems|Morgan Vale|morgan.vale@example.com|Lumen Works|Wrote automated tests/);
    expect((await fakeCalls()).count).toBe(before + 1);
  } finally {
    await putLlm(page, { provider: "none" });
  }
});
