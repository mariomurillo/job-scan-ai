import { expect, test } from "@playwright/test";
import { FAKE_BASE, FAKE_KEY, putLlm } from "./helpers";

test.skip(!!process.env.E2E_BASE_URL, "needs the fake provider and a backend started by Playwright");
test.describe.configure({ mode: "serial" });

test.beforeEach(async ({ page }) => {
  await putLlm(page, { target: "openai_compatible", base_url: "", model: "" });
  await putLlm(page, { provider: "none" });
});
test.afterAll(async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL });
  await ctx.request.put("/api/v1/settings/llm", { data: { provider: "none" } });
  await ctx.close();
});

test("disabled by default: banner in Settings and notice on the scan page, dismissible", async ({ page }) => {
  await page.goto("/");
  const notice = page.getByText("AI skill extraction is off.").first();
  await expect(notice).toBeVisible();
  await expect(page.getByRole("link", { name: "Set it up in Settings" })).toBeVisible();
  await page.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByRole("link", { name: "Set it up in Settings" })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Dismiss" })).toHaveCount(0);

  await page.goto("/settings");
  await expect(page.getByText("AI skill extraction is off. Scans use the built-in engine.")).toBeVisible();
});

test("key status comes from the environment; no password input; no key in any response", async ({ page }) => {
  const seen: string[] = [];
  page.on("response", (r) => {
    if (r.url().includes("/api/")) void r.text().then((t) => seen.push(t), () => undefined);
  });
  await page.goto("/settings");
  await expect(page.locator("#provider-openai_compatible-key")).toContainText("Key found");
  await expect(page.locator("#provider-gemini-key")).toContainText("No key");
  await expect(page.locator("#provider-gemini-key")).toContainText("RESUMATCH_GEMINI_API_KEY");

  await page.getByLabel("Gemini").check();
  await expect(page.getByRole("button", { name: "Save and enable" })).toBeDisabled();

  expect(await page.locator("input[type=password]").count()).toBe(0);
  const html = await page.content();
  await page.waitForTimeout(300);
  expect(html).not.toContain(FAKE_KEY);
  expect(seen.length).toBeGreaterThan(0);
  expect(seen.join("\n")).not.toContain(FAKE_KEY);
});

test("configure URL and model, test the connection, save and enable", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("OpenAI-compatible").check();
  await page.getByLabel("Base URL").fill(`${FAKE_BASE}/v1`);
  await page.getByLabel("Model", { exact: true }).fill("e2e-model");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();

  await page.getByRole("button", { name: "Test connection" }).click();
  await expect(page.getByText(/Connected in \d+ ms/)).toBeVisible();

  await page.getByRole("button", { name: "Save and enable" }).click();
  await expect(page.getByText("OpenAI-compatible is now enabled.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("OpenAI-compatible")).toBeChecked();
});

test("a metadata address is rejected under the field", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("OpenAI-compatible").check();
  await page.getByLabel("Base URL").fill("http://169.254.169.254/v1");
  await page.getByLabel("Model", { exact: true }).fill("e2e-model");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("This URL is not allowed.")).toBeVisible();
  await expect(page.getByLabel("Base URL")).toHaveAttribute("aria-invalid", "true");
});
