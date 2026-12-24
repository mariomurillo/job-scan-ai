import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { resetRewriteMock, rewriteHandlers, seedRewriteMock } from "../../../mocks/rewriteHandlers";
import { userCaseRewrite } from "../../../mocks/rewriteReportFixtures";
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
  seedRewriteMock(userCaseRewrite());
  renderRewrite("/rewrites/rw-1");
  await userEvent.click(await screen.findByRole("button", { name: "Add your location" }));
  return screen.findByRole("dialog", { name: "Your location" });
}

async function fill(dlg: HTMLElement, city: string, region: string, attest = true) {
  await userEvent.clear(within(dlg).getByLabelText("City"));
  await userEvent.type(within(dlg).getByLabelText("City"), city);
  await userEvent.selectOptions(within(dlg).getByLabelText("State or country"), region);
  if (attest) await userEvent.click(within(dlg).getByLabelText("This is true"));
}

describe("LocationForm", () => {
  it("is a modal with focus inside, a privacy note and closes with Escape", async () => {
    const dlg = await openForm();
    expect(dlg).toHaveAttribute("aria-modal", "true");
    expect(dlg.contains(document.activeElement)).toBe(true);
    expect(within(dlg).getByText(/never sent to an AI provider/)).toBeInTheDocument();
    expect(within(dlg).getByLabelText("City")).toHaveAttribute("maxlength", "40");
    expect(within(dlg).getByLabelText("City")).toHaveAttribute("autocomplete", "address-level2");
    expect(within(dlg).getByRole("option", { name: "Colombia" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("validates on the client without calling the server", async () => {
    let puts = 0;
    server.use(http.put(`${B}/rewrites/:rid/location`, () => ((puts += 1), apiErr(500, "x"))));
    const dlg = await openForm();
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Enter a city.");
    await fill(dlg, "bogota 1", "Colombia", false);
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent(/letters only/);
    await userEvent.clear(within(dlg).getByLabelText("City"));
    await userEvent.type(within(dlg).getByLabelText("City"), "Bogota");
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent("Confirm that this is true");
    expect(puts).toBe(0);
  });

  it("asks for a 2-letter code in the state option", async () => {
    const dlg = await openForm();
    await userEvent.type(within(dlg).getByLabelText("City"), "Austin");
    await userEvent.selectOptions(within(dlg).getByLabelText("State or country"), "US or Canada state code");
    await userEvent.click(within(dlg).getByLabelText("This is true"));
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    expect(within(dlg).getByRole("alert")).toHaveTextContent(/2-letter state code/);
    await userEvent.type(within(dlg).getByLabelText("State code (2 letters)"), "tx");
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Austin, TX")).toBeInTheDocument();
  });

  it("saves, flips the report row to Fixed and shows the location with Remove", async () => {
    const dlg = await openForm();
    await fill(dlg, "Bogota", "Colombia");
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Bogota, Colombia")).toBeInTheDocument();
    expect(screen.getByText("Added by you")).toBeInTheDocument();
    const row = document.querySelector('[data-check-id="searchability.contact_address"]') as HTMLElement;
    expect(within(row).getByText("Fixed")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove location Bogota" }));
    expect(await screen.findByRole("button", { name: "Add your location" })).toBeInTheDocument();
  });

  it.each([
    ["location_not_attested", "attested", 422, /Confirm that this is true/],
    ["location_format", "city", 422, /City|letters only/],
    ["location_format", "region", 422, /2-letter state code or a listed country/],
    ["location_not_allowed", undefined, 422, /Only a city and a state or country/],
    ["location_not_needed", undefined, 409, /already shows a location/],
    ["location_rejected", undefined, 422, /did not pass verification/],
    ["rewrite_locked", undefined, 409, /already applied/],
    ["rewrite_outdated", undefined, 409, /out of date/],
    ["validation_error", undefined, 422, /Check the fields/],
  ] as const)("shows %s (%s) from the server inside the dialog", async (code, field, status, re) => {
    server.use(http.put(`${B}/rewrites/:rid/location`, () => apiErr(status, code, undefined, field)));
    const dlg = await openForm();
    await fill(dlg, "Bogota", "Colombia");
    await userEvent.click(within(dlg).getByRole("button", { name: "Add to contact line" }));
    expect(await within(dlg).findByRole("alert")).toHaveTextContent(re);
    if (field) expect(within(dlg).getByLabelText(field === "city" ? "City" : field === "region" ? "State or country" : "This is true")).toHaveAttribute("aria-describedby", `loc-err-${field}`);
  });

  it("is not offered when the resume already has a location", async () => {
    seedRewriteMock(userCaseRewrite({ location_needed: false, report_items: [] }));
    renderRewrite("/rewrites/rw-1");
    await screen.findByText("Report recommendations", { selector: "h2" });
    expect(screen.queryByRole("button", { name: "Add your location" })).toBeNull();
  });
});
