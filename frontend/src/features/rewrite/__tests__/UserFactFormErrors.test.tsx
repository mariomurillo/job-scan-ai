import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { apiErr, openFactDialog as openForm } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

const TEXT = "Deployed kubernetes clusters for a team";

async function fillAndSubmit() {
  const dlg = await openForm();
  await userEvent.click(within(dlg).getByLabelText("As a new bullet in that experience"));
  await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
  await userEvent.type(within(dlg).getByLabelText(/What did you do with it\?/), TEXT);
  await userEvent.click(within(dlg).getByLabelText(/I confirm this is true/));
  await userEvent.click(within(dlg).getByRole("button", { name: "Add to my CV" }));
  return dlg;
}

describe("UserFactForm server errors", () => {
  it.each([
    ["fact_without_keyword", /must name the skill/, "statement"],
    ["fact_not_allowed", /Dates, degrees and contact details/, "statement"],
    ["fact_extra_skill", /another skill/, "statement"],
    ["fact_new_entity", /not in your resume/, "statement"],
    ["fact_format", /one plain sentence/, "statement"],
    ["fact_language", /in English/, "statement"],
    ["fact_not_attested", /Confirm that this is true/, "attested"],
    ["entry_not_found", /no longer exists/, "entry"],
    ["fact_entry_required", /Choose the job where you used/, "entry"],
    ["fact_entry_count", /up to 3 jobs/, "entry"],
    ["fact_target_not_allowed", /only be added as a bullet with a real example/, "target"],
    ["fact_no_skills_section", /no skills section/, "target"],
    ["fact_limit", /reached the limit/, "form"],
    ["fact_duplicate", /already added this skill/, "form"],
    ["fact_unknown_skill", /can.t be added\. Pick one/, "form"],
    ["rewrite_locked", /already applied/, "form"],
  ])("%s is shown next to its field and keeps what was typed", async (code, text, field) => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, code)));
    const dlg = await fillAndSubmit();
    const alert = await within(dlg).findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert.id).toBe(`err-${field}`);
    expect(within(dlg).getByLabelText(/What did you do with it\?/)).toHaveValue(TEXT);
    expect(within(dlg).getByLabelText(/Data Analyst/)).toBeChecked();
  });

  it("fact_extra_skill lists the other skills from details", async () => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, "fact_extra_skill", { skills: ["Docker", "Helm"] }, "statement")));
    const dlg = await fillAndSubmit();
    expect(await within(dlg).findByRole("alert")).toHaveTextContent("Docker, Helm");
  });

  it.each([
    ["validation_error", "statement", "statement"],
    ["validation_error", "entry_ids", "entry"],
    ["validation_error", "attested", "attested"],
    ["validation_error", "target", "target"],
    ["fact_rejected", undefined, "statement"],
  ])("real backend code %s (field %s) lands on %s", async (code, apiField, field) => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, code, undefined, apiField)));
    const dlg = await fillAndSubmit();
    const alert = await within(dlg).findByRole("alert");
    expect(alert.id).toBe(`err-${field}`);
  });

  it("describes it by the alert", async () => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, "fact_entry_required", undefined, "entry_ids")));
    const dlg = await fillAndSubmit();
    await screen.findByRole("alert");
    const group = within(dlg).getByRole("group", { name: /Where did you use it\?/ });
    expect(group).toHaveAttribute("aria-describedby", "err-entry");
  });
});
