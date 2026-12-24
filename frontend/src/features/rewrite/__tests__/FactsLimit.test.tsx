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

const fact = (n: number) => ({ canonical: `s${n}`, target: "skills", entry_id: null, statement: null, attested: true, id: `u${n}`, created_at: "t", has_number: false });
function full(current = 10, hardMax = 50) {
  const rw = sampleRewrite();
  return { ...rw, user_facts: Array.from({ length: current }, (_, i) => fact(i + 1)), facts_limit: { current, default: 10, hard_max: hardMax } };
}
const serve = (rw: ReturnType<typeof full>) => server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));

describe("facts limit", () => {
  it("shows the notice proactively when the list is full, and not otherwise", async () => {
    serve(full(10));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    expect(within(n).getByRole("status")).toHaveTextContent("You reached the limit of 10 facts for this draft.");
    expect(n).toHaveTextContent(/From your resume only/);
  });

  it("does not show the notice below the limit", async () => {
    serve({ ...full(3), facts_limit: { current: 10, default: 10, hard_max: 50 } });
    renderRewrite("/rewrites/rw-1");
    await screen.findByText("Added by you");
    expect(screen.queryByTestId("facts-limit-notice")).toBeNull();
  });

  it("raises the limit with the stepper and Raise limit, then lets the user retry", async () => {
    serve(full(10));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    const input = within(n).getByLabelText("New limit") as HTMLInputElement;
    expect(input).toHaveAttribute("min", "11");
    expect(input).toHaveAttribute("max", "50");
    expect(input.value).toBe("15");
    await userEvent.click(within(n).getByRole("button", { name: "Add 5 to the limit" }));
    expect(input.value).toBe("20");
    let sent: unknown = null;
    server.use(
      http.patch(`${B}/rewrites/:rid/facts/limit`, async ({ request }) => {
        sent = await request.json();
        return Response.json({ ...full(10), facts_limit: { current: 20, default: 10, hard_max: 50 } });
      }),
    );
    await userEvent.click(within(n).getByRole("button", { name: "Raise limit" }));
    await screen.findByText("Added by you");
    expect(sent).toEqual({ max_facts: 20 });
    expect(screen.queryByTestId("facts-limit-notice")).toBeNull();
  });

  it("is keyboard operable (Enter in the field submits)", async () => {
    serve(full(10));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    let sent: unknown = null;
    server.use(http.patch(`${B}/rewrites/:rid/facts/limit`, async ({ request }) => ((sent = await request.json()), Response.json(full(10)))));
    const input = within(n).getByLabelText("New limit");
    await userEvent.clear(input);
    await userEvent.type(input, "12{Enter}");
    expect(sent).toEqual({ max_facts: 12 });
  });

  it("rejects values outside the allowed range without calling the server", async () => {
    serve(full(10));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    let calls = 0;
    server.use(http.patch(`${B}/rewrites/:rid/facts/limit`, () => ((calls += 1), apiErr(500, "x"))));
    const input = within(n).getByLabelText("New limit");
    for (const v of ["10", "51", "abc"]) {
      await userEvent.clear(input);
      await userEvent.type(input, v);
      await userEvent.click(within(n).getByRole("button", { name: "Raise limit" }));
      expect(within(n).getByRole("alert")).toHaveTextContent("Enter a whole number from 11 to 50.");
    }
    expect(calls).toBe(0);
  });

  it.each([
    ["fact_limit_out_of_range", /between 10 and 50/],
    ["fact_limit_below_count", /Remove some first/],
    ["rewrite_locked", /already applied/],
  ])("shows a clear message for %s", async (code, text) => {
    serve(full(10));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    server.use(http.patch(`${B}/rewrites/:rid/facts/limit`, () => apiErr(code === "rewrite_locked" ? 409 : 422, code)));
    await userEvent.click(within(n).getByRole("button", { name: "Raise limit" }));
    expect(await within(n).findByRole("alert")).toHaveTextContent(text);
  });

  it("at the hard max shows an explanation instead of the control", async () => {
    serve(full(50, 50));
    renderRewrite("/rewrites/rw-1");
    const n = await screen.findByTestId("facts-limit-notice");
    expect(n).toHaveTextContent("You reached the limit of 50 facts for this draft.");
    expect(n).toHaveTextContent(/highest limit allowed \(50 facts\)/);
    expect(within(n).queryByLabelText("New limit")).toBeNull();
    expect(within(n).queryByRole("button", { name: "Raise limit" })).toBeNull();
  });

  it("raising the limit from the dialog after fact_limit keeps the entered fact", async () => {
    server.use(http.post(`${B}/rewrites/:rid/facts`, () => apiErr(422, "fact_limit", { current: 10, hard_max: 50 })));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "I have this experience: Kubernetes" }));
    const dlg = await screen.findByRole("dialog", { name: /Add your experience: Kubernetes/ });
    await userEvent.click(within(dlg).getByLabelText("As a bullet in an existing entry"));
    await userEvent.selectOptions(within(dlg).getByLabelText("Entry"), "e1");
    const text = "Deployed kubernetes clusters for a team";
    await userEvent.type(within(dlg).getByLabelText("Describe what you did"), text);
    await userEvent.click(within(dlg).getByLabelText(/This is true/));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to my resume" }));
    // the error carries the limit, the cached draft is not full yet: the message is shown once
    expect(await within(dlg).findByRole("alert")).toHaveTextContent("You reached the limit of 10 facts for this draft.");
    expect(within(dlg).getByLabelText("Describe what you did")).toHaveValue(text);
  });

  it("dialog opened on a full draft shows the control and, after raising, the entered data stays", async () => {
    const rw = full(10);
    server.use(
      http.get(`${B}/rewrites/:rid`, () => Response.json({ ...rw, gaps: sampleRewrite().gaps })),
      http.patch(`${B}/rewrites/:rid/facts/limit`, () => Response.json({ ...rw, facts_limit: { current: 15, default: 10, hard_max: 50 }, gaps: sampleRewrite().gaps })),
    );
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "I have this experience: Kubernetes" }));
    const dlg = await screen.findByRole("dialog", { name: /Add your experience: Kubernetes/ });
    await userEvent.click(within(dlg).getByLabelText("As a bullet in an existing entry"));
    const text = "Deployed kubernetes clusters for a team";
    await userEvent.type(within(dlg).getByLabelText("Describe what you did"), text);
    await userEvent.click(within(dlg).getByRole("button", { name: "Raise limit" }));
    await within(dlg).findByLabelText("Describe what you did");
    expect(within(dlg).queryByTestId("facts-limit-notice")).toBeNull();
    expect(within(dlg).getByLabelText("Describe what you did")).toHaveValue(text);
  });
});
