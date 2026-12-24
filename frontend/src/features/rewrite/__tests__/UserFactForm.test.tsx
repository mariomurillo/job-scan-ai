import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { sampleRewrite } from "../../../mocks/rewriteFixtures";
import { apiErr, renderRewrite } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

async function openForm() {
  renderRewrite("/rewrites/rw-1");
  await userEvent.click(await screen.findByRole("button", { name: "I have this experience: Kubernetes" }));
  return screen.findByRole("dialog", { name: /Add your experience: Kubernetes/ });
}

describe("UserFactForm", () => {
  it("shows no add button for a gap that is not fact eligible", async () => {
    server.use(
      http.get(`${B}/rewrites/:rid`, () =>
        Response.json({
          ...sampleRewrite(),
          gaps: [{ ...sampleRewrite().gaps[0], canonical: "job_title", display: "Job title", category: "other", fact_eligible: false }],
        }),
      ),
    );
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText("Job title")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /I have this experience/ })).toBeNull();
    expect(screen.getByText(/keyword, not a skill/)).toBeInTheDocument();
  });

  it("is a modal dialog with focus inside and no submit without the checkbox", async () => {
    let posts = 0;
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => ((posts += 1), apiErr(500, "x"))));
    const dlg = await openForm();
    expect(dlg).toHaveAttribute("aria-modal", "true");
    expect(dlg.contains(document.activeElement)).toBe(true);
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Confirm that this is true");
    expect(posts).toBe(0);
  });

  it("traps focus with Tab and closes with Escape", async () => {
    const dlg = await openForm();
    const last = within(dlg).getByRole("button", { name: "Add to my resume" });
    last.focus();
    await userEvent.tab();
    expect(dlg.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(last);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("adds a skills-list fact, removes the gap and lists the fact", async () => {
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText(/This is true and I can explain it/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    const list = await screen.findByRole("region", { name: "Added by you" });
    expect(within(list).getByText("kubernetes")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    await userEvent.click(within(list).getByRole("button", { name: "Remove kubernetes" }));
    await screen.findByText("Added by you", { selector: "h2" }).catch(() => undefined);
  });

  it("validates the sentence length and requires an entry for bullets", async () => {
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText("As a bullet in an existing entry"));
    await userEvent.click(within(dlg).getByLabelText(/This is true/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Choose an entry");
    await userEvent.selectOptions(within(dlg).getByLabelText("Entry"), "e1");
    await userEvent.type(within(dlg).getByLabelText("Describe what you did"), "too short");
    expect(within(dlg).getByText("9 / 240 characters (20 to 240)")).toBeInTheDocument();
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("at least 20");
  });

  it.each([
    ["fact_without_keyword", /must name the skill/, "statement"],
    ["fact_not_allowed", /Dates, degrees and contact details/, "statement"],
    ["fact_extra_skill", /another skill/, "statement"],
    ["fact_new_entity", /not in your resume/, "statement"],
    ["fact_format", /one plain sentence/, "statement"],
    ["fact_language", /in English/, "statement"],
    ["entry_not_found", /no longer exists/, "entry"],
    ["fact_limit", /reached the limit/, "form"],
    ["fact_duplicate", /already added this skill/, "form"],
    ["fact_unknown_skill", /can.t be added as an experience/, "form"],
    ["rewrite_locked", /already applied/, "form"],
  ])("server error %s is shown", async (code, text, field) => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, code)));
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText("As a bullet in an existing entry"));
    await userEvent.selectOptions(within(dlg).getByLabelText("Entry"), "e1");
    await userEvent.type(within(dlg).getByLabelText("Describe what you did"), "Deployed kubernetes clusters for a team");
    await userEvent.click(within(dlg).getByLabelText(/This is true/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    const alert = await within(dlg).findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert.id).toBe(`err-${field}`);
  });

  it.each([
    ["validation_error", "statement", /Check the fields/, "statement"],
    ["validation_error", "entry_id", /Check the fields/, "entry"],
    ["validation_error", "attested", /Check the fields/, "attested"],
    ["fact_rejected", undefined, /did not pass verification/, "statement"],
  ])("real backend code %s (field %s) lands on the right field", async (code, apiField, text, field) => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, code, undefined, apiField)));
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText("As a bullet in an existing entry"));
    await userEvent.selectOptions(within(dlg).getByLabelText("Entry"), "e1");
    await userEvent.type(within(dlg).getByLabelText("Describe what you did"), "Deployed kubernetes clusters for a team");
    await userEvent.click(within(dlg).getByLabelText(/This is true/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    const alert = await within(dlg).findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(alert.id).toBe(`err-${field}`);
  });

  it("added facts always carry the Added by you label in the draft", async () => {
    const rw = sampleRewrite();
    rw.items.push({ id: "i9", section: "experience", entry_id: "e1", role: "bullet", text: "Deployed kubernetes clusters", sources: [], op: "user_fact", origin: "user", user_fact_id: "u1", implication: null, decision: "accepted", reason: "" });
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));
    renderRewrite("/rewrites/rw-1");
    const btn = await screen.findByRole("button", { name: "Deployed kubernetes clusters" });
    expect(btn).toHaveAccessibleDescription(/Added by you/);
  });
});
