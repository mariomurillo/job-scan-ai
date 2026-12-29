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

  it.each(["ai", "template"] as const)("requires explicit insertion and confirmation for %s wording", async (source) => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    let body: Record<string, unknown> = {};
    server.use(http.post(`${B}/rewrites/:rid/facts/suggest`, async ({ request }) => {
      body = await request.json() as Record<string, unknown>;
      return Response.json({ source, statement: "Demonstrated communication skills by explaining API changes to the team.", verified: true, draft_revision: "rev-1" });
    }));
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    const context = within(dlg).getByLabelText("What did you do that shows this skill?");
    await userEvent.type(context, "Explained API changes to the team");
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    const use = await within(dlg).findByRole("button", { name: "Use suggestion" });
    expect(within(dlg).getByText(source === "template"
      ? "Review this wording based directly on your note"
      : "Review the suggested wording")).toBeInTheDocument();
    expect(body).toEqual({ canonical: "knowledge sharing", entry_id: "e1", context: "Explained API changes to the team" });
    const field = within(dlg).getByLabelText(/What did you do with it/);
    expect(field).toHaveValue("");
    await userEvent.click(use);
    expect(field).toHaveValue("Demonstrated communication skills by explaining API changes to the team.");
    expect(within(dlg).getByLabelText(ATTEST)).not.toBeChecked();
  });

  it("previews selected experience context before sharing and carries its verified revision to save", async () => {
    let suggestBody: Record<string, unknown> = {};
    let saveBody: Record<string, unknown> = {};
    server.use(
      http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))),
      http.post(`${B}/rewrites/:rid/facts/suggest/context-preview`, async ({ request }) => {
        expect(await request.json()).toEqual({ canonical: "knowledge sharing", entry_id: "e1", context: "Explained API changes to the team", context_mode: "selected_experience" });
        return Response.json({ entry_id: "e1", draft_revision: "rev-7", provider: "ollama", context_mode: "selected_experience", note: "Explained API changes to the team", selected_bullets: ["Coordinated API release"], preview_text: "Skill: Knowledge sharing\\nNote: Explained API changes to the team\\nExperience fragment: Coordinated API release", preview_token: "preview-7", requires_consent: false, consent_valid: true });
      }),
      http.post(`${B}/rewrites/:rid/facts/suggest`, async ({ request }) => {
        suggestBody = await request.json() as Record<string, unknown>;
        return Response.json({ source: "ai", statement: "Explained API changes to the team to coordinate the release.", verified: true, draft_revision: "rev-7" });
      }),
      http.post(`${B}/rewrites/:rid/facts`, async ({ request }) => {
        saveBody = await request.json() as Record<string, unknown>;
        return Response.json(sampleRewrite());
      }),
    );
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    await userEvent.type(within(dlg).getByLabelText("What did you do that shows this skill?"), "Explained API changes to the team");
    await userEvent.click(within(dlg).getByLabelText("Include selected fragments from this experience"));
    await userEvent.click(within(dlg).getByRole("button", { name: "Preview what would be shared" }));
    expect(await within(dlg).findByText("Redacted text for this request")).toBeInTheDocument();
    expect(within(dlg).getByText(/Experience fragment: Coordinated API release/)).toBeInTheDocument();
    expect(within(dlg).queryByRole("button", { name: "Use suggestion" })).toBeNull();
    await userEvent.click(within(dlg).getByLabelText("I reviewed this preview and want to share it for this suggestion."));
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    expect(await within(dlg).findByRole("button", { name: "Use suggestion" })).toBeInTheDocument();
    expect(suggestBody).toEqual({ canonical: "knowledge sharing", entry_id: "e1", context: "Explained API changes to the team", context_mode: "selected_experience", draft_revision: "rev-7", preview_token: "preview-7", consent_to_share: true });
    await userEvent.click(within(dlg).getByRole("button", { name: "Use suggestion" }));
    await userEvent.click(within(dlg).getByLabelText(ATTEST));
    await userEvent.click(within(dlg).getByRole("button", { name: SUBMIT }));
    await waitFor(() => expect(saveBody.expected_revision).toBe("rev-7"));
  });

  it("keeps a preview separate from edits made while a suggestion is pending", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    let resolve!: (r: Response) => void;
    server.use(http.post(`${B}/rewrites/:rid/facts/suggest`, () => new Promise<Response>((r) => { resolve = r; })));
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    await userEvent.type(within(dlg).getByLabelText("What did you do that shows this skill?"), "Explained API changes to the team");
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    const field = within(dlg).getByLabelText(/What did you do with it/);
    await userEvent.type(field, "My own wording stays here");
    resolve(Response.json({ statement: "AI preview statement for knowledge sharing.", verified: true, draft_revision: "rev-1" }));
    expect(await within(dlg).findByText("AI preview statement for knowledge sharing.")).toBeInTheDocument();
    expect(field).toHaveValue("My own wording stays here");
  });

  it("discards a pending response when the selected experience changes and allows a new request", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    const pending: Array<(r: Response) => void> = [];
    let calls = 0;
    server.use(http.post(`${B}/rewrites/:rid/facts/suggest`, () => {
      calls += 1;
      return new Promise<Response>((resolve) => pending.push(resolve));
    }));
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    await userEvent.type(within(dlg).getByLabelText("What did you do that shows this skill?"), "Explained API changes to the team");
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    await userEvent.click(within(dlg).getByLabelText(/Support Engineer/));
    const generate = within(dlg).getByRole("button", { name: "Generate suggestion" });
    expect(generate).toBeEnabled();
    await userEvent.type(within(dlg).getByLabelText("What did you do that shows this skill?"), "Explained API changes to the support team");
    await userEvent.click(generate);
    await waitFor(() => expect(calls).toBe(2));
    pending[0]!(Response.json({ statement: "Stale response from the first experience.", verified: true, draft_revision: "rev-1" }));
    pending[1]!(Response.json({ statement: "New response from the second experience.", verified: true, draft_revision: "rev-2" }));
    expect(await within(dlg).findByText("New response from the second experience.")).toBeInTheDocument();
    expect(within(dlg).queryByText("Stale response from the first experience.")).toBeNull();
    expect(within(dlg).getByLabelText("What did you do that shows this skill?")).toHaveValue("Explained API changes to the support team");
  });

  it.each([
    [409, "llm_rewrite_unavailable", "Enable an AI provider"],
    [422, "llm_suggestion_unsupported", "could not be verified against your note"],
  ])("keeps manual entry usable for suggestion error %s (%s)", async (status, code, message) => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    let suggestions = 0;
    let factWrites = 0;
    server.use(
      http.post(`${B}/rewrites/:rid/facts/suggest`, () => ((suggestions += 1), apiErr(status, code))),
      http.post(`${B}/rewrites/:rid/facts`, () => ((factWrites += 1), apiErr(500, "unexpected"))),
    );
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Add a short note");
    expect(suggestions).toBe(0);
    const statement = within(dlg).getByLabelText(/What did you do with it/);
    await userEvent.type(statement, "I explained API changes to the team");
    await userEvent.type(within(dlg).getByLabelText("What did you do that shows this skill?"), "I explained API changes");
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    expect(await within(dlg).findByRole("alert")).toHaveTextContent(message);
    expect(statement).toHaveValue("I explained API changes to the team");
    expect(suggestions).toBe(1);
    expect(factWrites).toBe(0);
  });

  it("shows the consent instruction while preserving the manual statement", async () => {
    server.use(
      http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))),
      http.post(`${B}/rewrites/:rid/facts/suggest`, () => apiErr(409, "resume_consent_required")),
    );
    const dlg = await openForm("Knowledge sharing");
    await userEvent.click(within(dlg).getByLabelText(/Data Analyst/));
    await userEvent.type(within(dlg).getByLabelText(/What did you do with it/), "I explained API changes to the team");
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    expect(within(dlg).getByLabelText("What did you do that shows this skill?")).toHaveValue("I explained API changes to the team");
    await userEvent.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    expect(await within(dlg).findByRole("alert")).toHaveTextContent("Allow sending this skill and your note");
    expect(within(dlg).getByRole("link", { name: "AI settings" })).toHaveAttribute("href", "/settings");
    expect(within(dlg).getByRole("link", { name: "AI settings" })).toHaveAttribute("target", "_blank");
    expect(within(dlg).getByRole("link", { name: "AI settings" })).toHaveAttribute("rel", "noopener noreferrer");
    expect(within(dlg).getByLabelText(/What did you do with it/)).toHaveValue("I explained API changes to the team");
  });

  it("only offers AI wording for a soft skill and disables generation until one experience is selected", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))));
    const dlg = await openForm("Knowledge sharing");
    expect(within(dlg).getByRole("button", { name: "Suggest wording with AI" })).toBeInTheDocument();
    await userEvent.click(within(dlg).getByRole("button", { name: "Suggest wording with AI" }));
    expect(within(dlg).getByRole("button", { name: "Generate suggestion" })).toBeDisabled();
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

  it("suggests editable notes, fills only the note textarea, and blocks generation until placeholders are replaced", async () => {
    const user = userEvent.setup();
    const suggestedNote = "Shared weekly updates on [project tasks] with [my team]";
    const verifiedStatement =
      "Demonstrated knowledge sharing by sharing weekly updates on API tasks with engineers.";
    let suggestCalls = 0;

    server.use(
      http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))),
      http.post(`${B}/rewrites/:rid/facts/suggest-note`, () =>
        Response.json({
          suggestions: [
            {
              note: suggestedNote,
              has_placeholders: true,
              focus: "action_and_audience",
            },
          ],
          source: "ai",
          guidance: null,
        }),
      ),
      http.post(`${B}/rewrites/:rid/facts/suggest`, () => {
        suggestCalls += 1;
        return Response.json({
          statement: verifiedStatement,
          source: "ai",
          verified: true,
          draft_revision: "rev-2",
          verification_code: "verified",
        });
      }),
    );

    const dlg = await openForm("Knowledge sharing");
    await user.click(within(dlg).getByLabelText(/Data Analyst/));
    await user.click(within(dlg).getByRole("button", { name: /Suggest wording with AI/i }));
    await user.click(within(dlg).getByRole("button", { name: "Suggest a note" }));
    await user.click(await within(dlg).findByRole("button", { name: suggestedNote }));

    const noteInput = within(dlg).getByLabelText("What did you do that shows this skill?");
    expect(noteInput).toHaveValue(suggestedNote);
    expect(within(dlg).getByLabelText(/What did you do with it/)).toHaveValue("");
    expect(within(dlg).getByRole("checkbox")).not.toBeChecked();
    expect(within(dlg).getByText(/Replace the text in \[brackets\]/)).toBeInTheDocument();

    await user.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));
    expect(suggestCalls).toBe(0);
    expect(within(dlg).getByRole("alert")).toHaveTextContent(/Replace the \[placeholders\]/);

    await user.clear(noteInput);
    await user.type(noteInput, "Shared weekly updates on API tasks with engineers");
    await user.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));

    expect(await within(dlg).findByText(verifiedStatement)).toBeInTheDocument();
    expect(suggestCalls).toBe(1);
  });

  it("shows specific verification_reason guidance and clickable recovery notes on 422", async () => {
    const user = userEvent.setup();
    const recoveryNote = "Communicated priorities clearly on [tasks] with [team]";

    server.use(
      http.get(`${B}/rewrites/:rid`, () => Response.json(sampleRewrite({ gaps: mixedGaps }))),
      http.post(`${B}/rewrites/:rid/facts/suggest`, () =>
        Response.json(
          {
            error: {
              code: "llm_suggestion_unsupported",
              message: "Unsupported",
              details: {
                verification_reason: "action_or_scope",
                suggested_notes: [
                  {
                    note: recoveryNote,
                    has_placeholders: true,
                    focus: "clarify_current_note",
                  },
                ],
              },
            },
          },
          { status: 422 },
        ),
      ),
    );

    const dlg = await openForm("Knowledge sharing");
    await user.click(within(dlg).getByLabelText(/Data Analyst/));
    await user.click(within(dlg).getByRole("button", { name: /Suggest wording with AI/i }));
    await user.type(
      within(dlg).getByLabelText("What did you do that shows this skill?"),
      "work with transparency",
    );
    await user.click(within(dlg).getByRole("button", { name: "Generate suggestion" }));

    expect(await within(dlg).findByRole("alert")).toHaveTextContent(
      /stronger action or broader scope/,
    );
    const recoveryBtn = within(dlg).getByRole("button", { name: recoveryNote });
    expect(recoveryBtn).toBeInTheDocument();

    await user.click(recoveryBtn);
    expect(within(dlg).getByLabelText("What did you do that shows this skill?")).toHaveValue(
      recoveryNote,
    );
    expect(within(dlg).queryByRole("alert")).not.toBeInTheDocument();
  });
});
