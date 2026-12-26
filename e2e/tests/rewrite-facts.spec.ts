import { expect, test } from "@playwright/test";
import { scanPasted } from "./helpers";
import { JOB_JAVA, STR, acceptAll, addFact, downloaded, generate, openFactForm, pickEntry, rc, zipEntry } from "./rewrite-helpers";

const STMT = "Provisioned cloud infrastructure with Terraform for the platform team.";

test("real backend rejects bad statements with readable messages", async ({ page }) => {
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  await generate(page);
  const dlg = await openFactForm(page, "Terraform");
  const cases: [string, RegExp][] = [
    ["Provisioned Terraform for the platform team in 2021.", /Dates, degrees and contact details/],
    ["Did some work. Then did more work with Terraform.", /one plain sentence/],
    ["Provisioned cloud infrastructure for the platform team.", /must name the skill/],
    ["Provisioned Terraform and Kubernetes and AWS for the platform.", /also names: AWS/],
    ["Provisioned Terraform modules at Globex for the platform team.", /not in your resume/],
  ];
  for (const [text, msg] of cases) {
    await dlg.getByLabel(STR.where).check();
    await pickEntry(dlg);
    await dlg.getByLabel(STR.statement).fill(text);
    await dlg.getByLabel(STR.attest).check();
    await dlg.getByRole("button", { name: STR.submit }).click();
    await expect(dlg.getByRole("alert").first()).toContainText(msg);
  }
  await expect(dlg).toBeVisible();
});

test("a confirmed fact is labelled, confirmed at export and written once", async ({ page }) => {
  await scanPasted(page, rc("senior_spring.txt"), JOB_JAVA());
  await generate(page);
  const dlg = await openFactForm(page, "Terraform");
  await addFact(dlg, { bullet: STMT });
  const list = page.getByRole("region", { name: "Added by you" });
  await expect(list).toContainText(/terraform/i);
  await expect(page.getByRole("button", { name: STMT })).toHaveAccessibleDescription(/Added by you/);
  await expect(page.locator('li[data-gap="terraform"]')).toHaveCount(0);
  const aws = await openFactForm(page, "AWS");
  await addFact(aws);
  await expect(list).toContainText(/aws/i);

  await acceptAll(page);
  const buf = await downloaded(page, () => page.getByRole("button", { name: "Download DOCX" }).click());
  const text = zipEntry(buf, "word/document.xml").replace(/<[^>]+>/g, "");
  expect(text.split(STMT).length - 1).toBe(1);
  expect(text).toMatch(/\bAWS\b/);

  // Removing the fact takes it out of the draft and the gap comes back.
  await list.getByRole("button", { name: /Remove terraform/i }).click();
  await expect(page.locator('li[data-gap="terraform"]')).toBeVisible();
});

const MANY_SKILLS_JOB = `Platform Engineer. Requirements: Terraform, AWS, Kubernetes, Ansible, Jenkins, Kafka, Redis, MongoDB, GraphQL, Golang, Rust, Elasticsearch, Prometheus, Grafana, Docker, PostgreSQL, Azure, Python.`;

test("raising the facts limit from the screen lets the user add one more", async ({ page }) => {
  await scanPasted(page, rc("senior_spring.txt"), MANY_SKILLS_JOB);
  await generate(page);
  const have = page.locator('button[aria-label^="I have used this: "]');
  expect(await have.count()).toBeGreaterThanOrEqual(11);
  for (let n = 1; n <= 10; n++) {
    await have.first().click();
    const d = page.getByRole("dialog");
    await addFact(d);
    await expect(d).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Added by you" }).locator("li")).toHaveCount(n);
  }
  const list = page.getByRole("region", { name: "Added by you" });
  await expect(list.getByTestId("facts-limit-notice")).toContainText("You reached the limit of 10 facts for this draft.");
  // At the limit the buttons are disabled; the user raises the limit from the notice.
  await expect(have.first()).toBeDisabled();
  await list.getByLabel("New limit").fill("15");
  await list.getByRole("button", { name: "Raise limit" }).click();
  await expect(list.getByTestId("facts-limit-notice")).toHaveCount(0);
  await have.first().click();
  await addFact(page.getByRole("dialog"));
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(list.locator("li")).toHaveCount(11);
  await expect(page.getByText("From your resume only").first()).toBeVisible();
});
