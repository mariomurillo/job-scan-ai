import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { rewriteHandlers, resetRewriteMock } from "../../../mocks/rewriteHandlers";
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

const card = (id: string) => document.querySelector<HTMLElement>(`[data-change-id="${id}"]`)!;

describe("review screen", () => {
  it("shows score, both panes and change cards without any editable text", async () => {
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByRole("region", { name: "Original resume" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Tailored resume" })).toBeInTheDocument();
    expect(screen.getByText(/Current 35 - with accepted changes 35 - estimated with all changes 52/)).toBeInTheDocument();
    expect(screen.getByText(/our own estimate, not a guarantee/)).toBeInTheDocument();
    expect(document.querySelectorAll("textarea, [contenteditable], input[type=text]")).toHaveLength(0);
    expect(screen.getByText("2 of 2 to review")).toBeInTheDocument();
  });

  it("clicking a generated sentence highlights exactly its source spans", async () => {
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: /Wrote weekly reports/, pressed: false }));
    const marked = [...document.querySelectorAll("[data-highlighted=true]")].map((e) => e.textContent);
    expect(marked).toEqual(["Wrote weekly reports for managers"]);
    expect(screen.getByText(/Source highlighted in your original: 1 passage/)).toBeInTheDocument();
  });

  it("clicking an unused original span says it was removed", async () => {
    renderRewrite("/rewrites/rw-1");
    await screen.findByRole("region", { name: "Original resume" });
    await userEvent.click(document.querySelector<HTMLElement>('[data-span-id="s4"]')!);
    expect(screen.getByText("Not used (removed)", { selector: "p" })).toBeInTheDocument();
  });

  it("accept and reject update the counter and the score", async () => {
    renderRewrite("/rewrites/rw-1");
    await screen.findByText(/2 of 2 to review/);
    await userEvent.click(within(card("c1")).getByRole("button", { name: "Accept" }));
    await screen.findByText(/1 of 2 to review/);
    expect(await screen.findByText(/with accepted changes 41/)).toBeInTheDocument();
    await userEvent.click(within(card("c2")).getByRole("button", { name: "Reject" }));
    await screen.findByText(/0 of 2 to review/);
  });

  it("Accept all leaves implied skills pending; implied has its own accept all", async () => {
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Accept all" }));
    await screen.findByText(/0 of 2 to review/);
    expect(screen.getByRole("button", { name: "Reject all" })).toBeDisabled();
    const implied = document.querySelector<HTMLElement>('[data-implied="java"]')!;
    expect(within(implied).getByRole("button", { name: "Accept" })).toBeEnabled();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    await userEvent.click(screen.getByRole("button", { name: "Accept all implied (1)" }));
    await waitFor(() => expect(within(implied).getByText("Accepted")).toBeInTheDocument());
  });

  it("implied card lists its chain and the anchor click highlights the span", async () => {
    renderRewrite("/rewrites/rw-1");
    const list = await screen.findByRole("list", { name: "Why we suggest it" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(within(list).getByText(/Spring Boot applications are written in Java/)).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("button", { name: /Built dashboards/ }));
    expect([...document.querySelectorAll("[data-highlighted=true]")].map((e) => e.textContent)).toEqual(["Built dashboards on Spring Boot services"]);
  });

  it("rejecting an implied skill moves it to gaps with the note", async () => {
    server.use(
      http.patch(`${B}/rewrites/:rid`, () => {
        const rw = sampleRewrite();
        rw.changes[2]!.decision = "rejected";
        rw.implied[0]!.status = "rejected";
        rw.gaps.push({ canonical: "java", display: "Java", category: "hard", importance: 0.9, suggestion: "", related_to: [], fact_eligible: true, allowed_targets: ["skills", "bullet"], required: false });
        return Response.json(rw);
      }),
    );
    renderRewrite("/rewrites/rw-1");
    const implied = (await screen.findByRole("region", { name: "Skills implied by your resume" })).querySelector<HTMLElement>('[data-implied="java"]')!;
    await userEvent.click(within(implied).getByRole("button", { name: "Reject" }));
    expect(await screen.findByText("Implied by spring boot, rejected by you")).toBeInTheDocument();
  });

  it("keyboard shortcuts j and a decide the selected change", async () => {
    renderRewrite("/rewrites/rw-1");
    await screen.findByText(/2 of 2 to review/);
    await userEvent.click(within(card("c1")).getByText("Moved"));
    card("c1").focus();
    await userEvent.keyboard("a");
    await screen.findByText(/1 of 2 to review/);
  });

  it("shows no_gain honestly with gaps and no optimistic all-changes figure", async () => {
    const rw = sampleRewrite();
    rw.estimate = { ...rw.estimate, after_all: 35, message_code: "no_gain" };
    server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText(/could not raise your match rate/)).toBeInTheDocument();
    expect(screen.queryByText("If you accept everything:")).toBeNull();
    expect(screen.getByRole("region", { name: "Missing skills you may have" })).toBeInTheDocument();
    expect(screen.getByText(/Related to Docker in your resume/)).toBeInTheDocument();
  });

  it("decision_conflict reverts the optimistic change and shows an error", async () => {
    server.use(http.patch(`${B}/rewrites/:rid`, () => apiErr(422, "decision_conflict", { change_ids: ["c1"], violations: ["x"] })));
    renderRewrite("/rewrites/rw-1");
    await screen.findByText(/2 of 2 to review/);
    await userEvent.click(within(card("c1")).getByRole("button", { name: "Accept" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/cannot be combined/);
    await screen.findByText(/2 of 2 to review/);
  });
});
