import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { mixedGaps, needsEntryFact, sampleRewrite } from "../../../mocks/rewriteFixtures";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { renderRewrite } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

const ok = { ...needsEntryFact, id: "u1", canonical: "jpa", display: "JPA/Hibernate", entry_ids: ["e1", "e3"], needs_entry: false, has_number: true, statement: "Tuned 12 JPA queries" };

describe("UserFactList and review page", () => {
  it("shows display, evidence labels and removes with an accessible name", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ user_facts: [ok] }))));
    renderRewrite("/rewrites/rw-1");
    const list = await screen.findByRole("region", { name: "Added by you" });
    expect(within(list).getByText("JPA/Hibernate")).toBeInTheDocument();
    expect(within(list).getByText(/Used at: Data Analyst.*; MAR 2015/)).toBeInTheDocument();
    expect(within(list).getByText(/Contains a number/)).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("button", { name: "Remove JPA/Hibernate" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Added by you" })).toBeNull());
  });

  it("flags a legacy fact that needs a job", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ user_facts: [needsEntryFact] }))));
    renderRewrite("/rewrites/rw-1");
    const list = await screen.findByRole("region", { name: "Added by you" });
    expect(within(list).getByRole("note")).toHaveTextContent("Remove it and add it again to link it to a job.");
    expect(within(list).queryByText(/Used at/)).toBeNull();
  });

  it("an unknown entry id gets the neutral label", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ user_facts: [{ ...ok, entry_ids: ["zzz"] }] }))));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText(/an entry that is no longer in your resume/)).toBeInTheDocument();
  });

  it("shows the fact_dropped warning with its count", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ warnings: ["fact_dropped", "fact_dropped"] }))));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText(/2 of your added skills were removed/)).toBeInTheDocument();
  });

  it("an old cached draft without entry_options shows the no-entries note", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json({ ...sampleRewrite({ gaps: mixedGaps }), entry_options: undefined })));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByRole("note")).toHaveTextContent(/could not find any job entries/);
  });

  it("'Add facts' focuses the first enabled gap button", async () => {
    const rw = sampleRewrite({ gaps: mixedGaps, report_items: [{ check_id: "recruiter.measurable_results", title: "Measurable results", status: "cannot_fix", action: "facts_form", change_ids: [], message: "m", kind: "word", fix: null } as never] });
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Add your own experience" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "I have used this: Terraform" }));
  });

  it("'Add facts' focuses the section when no button is enabled", async () => {
    const rw = sampleRewrite({ entry_options: [], gaps: mixedGaps, report_items: [{ check_id: "recruiter.measurable_results", title: "Measurable results", status: "cannot_fix", action: "facts_form", change_ids: [], message: "m", kind: "word", fix: null } as never] });
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Add your own experience" }));
    expect(document.activeElement).toBe(document.getElementById("missing-skills"));
  });

  it("an applied draft is read-only", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ status: "applied", gaps: mixedGaps, user_facts: [ok] }))));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByRole("button", { name: "I have used this: Terraform" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove JPA/Hibernate" })).toBeDisabled();
  });
});
