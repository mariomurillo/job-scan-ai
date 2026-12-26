import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { mixedGaps, sampleRewrite } from "../../../mocks/rewriteFixtures";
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

const SUBMIT = "Add to my CV";
const ATTEST = /I confirm this is true/;

describe("UserFactForm", () => {
  it("is a modal dialog with focus inside and no submit without the checkbox", async () => {
    let posts = 0;
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => ((posts += 1), apiErr(500, "x"))));
    const dlg = await openForm();
    expect(dlg).toHaveAttribute("aria-modal", "true");
    expect(dlg.contains(document.activeElement)).toBe(true);
    await userEvent.click(within(dlg).getByRole("button", { name: SUBMIT }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Confirm that this is true");
    expect(posts).toBe(0);
  });

  it("traps focus with Tab and Escape closes and returns focus to the gap button", async () => {
    const dlg = await openForm();
    const last = within(dlg).getByRole("button", { name: SUBMIT });
    last.focus();
    await userEvent.tab();
    expect(dlg.contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(last);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "I have used this: Kubernetes" })));
  });

  it("requires an experience for the skills target, with a fieldset, legend and required marker", async () => {
    let posts = 0;
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => ((posts += 1), apiErr(500, "x"))));
    const dlg = await openForm();
    const group = within(dlg).getByRole("group", { name: /Where did you use it\?/ });
    expect(group).toBeInTheDocument();
    await userEvent.click(within(dlg).getByLabelText(ATTEST));
    await userEvent.click(within(dlg).getByRole("button", { name: SUBMIT }));
    const alert = within(dlg).getByRole("alert");
    expect(alert).toHaveTextContent("Choose the job where you used this skill.");
    expect(alert.id).toBe("err-entry");
    expect(posts).toBe(0);
  });

  it("sends entry_ids (never entry_id) and lists the fact with its evidence", async () => {
    let body: Record<string, unknown> = {};
    server.use(http.post(`${B}/rewrites/:rid/facts`, async ({ request }) => { body = (await request.clone().json()) as Record<string, unknown>; return undefined; }));
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByLabelText(/Support Engineer/));
    expect(within(dlg).getByText("Choose up to 3.")).toBeInTheDocument();
    await userEvent.click(within(dlg).getByLabelText(ATTEST));
    await userEvent.click(within(dlg).getByRole("button", { name: SUBMIT }));
    const list = await screen.findByRole("region", { name: "Added by you" });
    expect(body).toEqual({ canonical: "kubernetes", target: "skills", entry_ids: ["e1", "e2"], statement: null, attested: true });
    expect(within(list).getByText("Kubernetes")).toBeInTheDocument();
    expect(within(list).getByText(/Used at: Data Analyst.*; Support Engineer/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    await userEvent.click(within(list).getByRole("button", { name: "Remove Kubernetes" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Added by you" })).toBeNull());
  });

  it("caps the experiences at 3 for skills and forces exactly one for a bullet", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ entry_options: [...sampleRewrite().entry_options, { id: "e4", label: "Fourth Job" }] }))));
    const dlg = await openForm();
    for (const n of [/Data Analyst/, /Support Engineer/, /MAR 2015/]) await userEvent.click(within(dlg).getByLabelText(n));
    expect(within(dlg).getByLabelText("Fourth Job")).toBeDisabled();
    await userEvent.click(within(dlg).getByLabelText("As a new bullet in that experience"));
    expect(within(dlg).getAllByRole("radio", { name: /Data Analyst|Support Engineer|MAR 2015|Fourth Job/ }).filter((r) => (r as HTMLInputElement).checked)).toHaveLength(1);
    expect(within(dlg).getByLabelText(/Data Analyst/)).toBeChecked();
    expect(within(dlg).getByText("Choose one.")).toBeInTheDocument();
  });

  it("validates the sentence length for bullets", async () => {
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByLabelText("As a new bullet in that experience"));
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.type(within(dlg).getByLabelText(/What did you do with it\?/), "too short");
    expect(within(dlg).getByText("9 / 240 characters (20 to 240)")).toBeInTheDocument();
    await userEvent.click(within(dlg).getByLabelText(ATTEST));
    await userEvent.click(within(dlg).getByRole("button", { name: SUBMIT }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("at least 20");
  });

  it("shows the alternative entry label and the job-not-listed notice", async () => {
    const dlg = await openForm();
    expect(within(dlg).getByLabelText(/MAR 2015 - JUL 2018 · "Technologies: Amazon Web Services…"/)).toBeInTheDocument();
    expect(within(dlg).getByText(/Don't see a job\?/)).toBeInTheDocument();
    expect(within(dlg).getByText(/not printed next to the skill/)).toBeInTheDocument();
  });

  it("a soft skill only offers the bullet target, with its note", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    const dlg = await openForm("Knowledge sharing");
    expect(within(dlg).queryByLabelText("In the skills list")).toBeNull();
    expect(within(dlg).getByLabelText("As a new bullet in that experience")).toBeChecked();
    expect(within(dlg).getByText(/can only be added as a bullet/)).toBeInTheDocument();
    expect(within(dlg).getByLabelText(/What did you do with it\?/)).toBeInTheDocument();
  });

  it("a gap without a skills section shows noSkillsSection", async () => {
    const gaps = [{ ...sampleRewrite().gaps[0]!, allowed_targets: ["bullet" as const] }];
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps }))));
    const dlg = await openForm();
    expect(within(dlg).getByText(/no skills section/)).toBeInTheDocument();
    expect(within(dlg).getByLabelText("As a new bullet in that experience")).toBeChecked();
  });
});
