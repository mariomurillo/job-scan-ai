import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setupServer } from "msw/node";
import { resetRewriteMock, rewriteHandlers, seedRewriteMock } from "../../../mocks/rewriteHandlers";
import { userCaseRewrite } from "../../../mocks/rewriteReportFixtures";
import ExportConfirm from "../ExportConfirm";
import { renderRewrite } from "./helpers";

const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

describe("review page with the user case", () => {
  it("shows the panel, the summary, a Layout card and the drop reason", async () => {
    seedRewriteMock(userCaseRewrite());
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText(/Estimated pages: 3 → 3/)).toBeInTheDocument();
    const rows = document.querySelectorAll("[data-check-id]");
    expect([...rows].map((r) => r.getAttribute("data-status"))).toEqual(["needs_input", "proposed", "proposed"]);
    const density = document.querySelector('[data-change-id="c_density"]') as HTMLElement;
    expect(within(density).getByText("Layout")).toBeInTheDocument();
    expect(within(density).getByText(/Standard spacing \(11 pt, 20 mm margins\)/)).toBeInTheDocument();
    expect(within(density).getByText(/Compact spacing \(10.5 pt, 15 mm margins\)/)).toBeInTheDocument();
    expect(density.querySelector("del")).toBeNull();
    const drop = document.querySelector('[data-change-id="c2"]') as HTMLElement;
    expect(drop.querySelector("del")).toHaveTextContent("Maintained a legacy wiki");
    expect(within(drop).getByText(/Not relevant/)).toBeInTheDocument();
  });

  it("Show the changes highlights the ids and focuses the first card", async () => {
    seedRewriteMock(userCaseRewrite());
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Show the changes for Page count" }));
    expect(document.querySelectorAll('[data-highlighted="true"]')).toHaveLength(2);
    expect(document.activeElement).toHaveAttribute("data-change-id", "c2");
  });

  it("Accept all accepts drops and density but leaves implications pending", async () => {
    seedRewriteMock(userCaseRewrite());
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Accept all" }));
    await screen.findAllByText("Accepted");
    expect(document.querySelector('[data-change-id="c_density"]')).toHaveAccessibleName(/Layout: Accepted/);
    expect(document.querySelector('[data-change-id="c2"]')).toHaveAccessibleName(/Removed: Accepted/);
    expect(document.querySelector('[data-change-id="c3"]')).toBeNull();
    expect(screen.getByRole("button", { name: /Accept all implied/ })).toBeEnabled();
  });

  it("labels the location item 'Added by you' in the preview", async () => {
    const rw = userCaseRewrite({ location_needed: false, user_location: { city: "Bogota", region: "Colombia", attested: true, created_at: "x" } });
    rw.items.push({ id: "loc1", section: "header", entry_id: null, role: "contact", text: "Bogota, Colombia", sources: [], op: "user_contact", origin: "user", user_fact_id: null, implication: null, decision: "pending", reason: "" });
    rw.changes.push({ id: "c_location", op: "user_contact", item_ids: ["loc1"], before: null, after: "Bogota, Colombia", sources: [], keywords: [], reason: "", decision: "pending", implication: null });
    seedRewriteMock(rw);
    renderRewrite("/rewrites/rw-1");
    await screen.findByRole("button", { name: "Bogota, Colombia" });
    expect(screen.getByRole("button", { name: "Bogota, Colombia" })).toHaveAccessibleDescription(/Added by you/);
    const card = document.querySelector('[data-change-id="c_location"]') as HTMLElement;
    expect(within(card).getByText("Your location")).toBeInTheDocument();
  });
});

describe("ExportConfirm", () => {
  it("lists the confirmed location among user-supplied data", () => {
    render(<ExportConfirm implied={[]} facts={[]} location={{ city: "Austin", region: "TX", attested: true, created_at: "x" }} onBack={() => undefined} onConfirm={() => undefined} />);
    expect(screen.getByText("Location you confirmed: Austin, TX")).toBeInTheDocument();
    expect(screen.getByText(/your confirmed location/)).toBeInTheDocument();
  });
});
