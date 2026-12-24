import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReportItem, ReportItemStatus } from "../../../api/rewriteTypes";
import { addressItem, pageItem, wordItem } from "../../../mocks/rewriteReportFixtures";
import ReportItemsPanel from "../ReportItemsPanel";

const noop = () => undefined;
const panel = (items: ReportItem[], over: Partial<React.ComponentProps<typeof ReportItemsPanel>> = {}) =>
  render(<ReportItemsPanel items={items} disabled={false} onShowChanges={noop} onOpenLocation={noop} onOpenFacts={noop} {...over} />);

describe("ReportItemsPanel", () => {
  it("shows the user case rows in order with report text and own message", () => {
    panel([addressItem(), wordItem(), pageItem()]);
    const rows = screen.getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(within(rows[0]!).getByText("Needs your input")).toBeInTheDocument();
    expect(within(rows[0]!).getByText("No address or location was found.")).toBeInTheDocument();
    expect(within(rows[0]!).getByText(/We cannot know where you live/)).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Proposed, review it")).toBeInTheDocument();
    expect(within(rows[2]!).getByText(/Estimated pages: 3/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /Report recommendations/ })).toBeInTheDocument();
    expect(screen.getByText("(2 of 3 handled)")).toBeInTheDocument();
  });

  it.each<[ReportItemStatus, string]>([
    ["fixed", "Fixed"],
    ["proposed", "Proposed, review it"],
    ["needs_input", "Needs your input"],
    ["cannot_fix", "Cannot be fixed without inventing"],
    ["not_applicable", "Not applicable"],
  ])("renders the %s badge as text", (status, label) => {
    panel([wordItem({ status, action: null })]);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("shows an empty message and no counter without items", () => {
    panel([]);
    expect(screen.getByText("Your report had no open recommendations.")).toBeInTheDocument();
    expect(screen.queryByText(/handled/)).toBeNull();
  });

  it("calls the right callback for each action", async () => {
    const show = vi.fn(), loc = vi.fn(), facts = vi.fn();
    const meas = wordItem({ check_id: "recruiter.measurable_results", title: "Measurable results", status: "cannot_fix", action: "facts_form", change_ids: [] });
    panel([addressItem(), pageItem(), meas], { onShowChanges: show, onOpenLocation: loc, onOpenFacts: facts });
    await userEvent.click(screen.getByRole("button", { name: "Show the changes for Page count" }));
    expect(show).toHaveBeenCalledWith(["c2", "c_density"]);
    await userEvent.click(screen.getByRole("button", { name: "Add your location" }));
    expect(loc).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Add your own experience" }));
    expect(facts).toHaveBeenCalled();
  });

  it("announces a status change", async () => {
    const { rerender } = panel([addressItem()]);
    rerender(<ReportItemsPanel items={[addressItem({ status: "fixed", action: null })]} disabled={false} onShowChanges={noop} onOpenLocation={noop} onOpenFacts={noop} />);
    expect(await screen.findByText("Address: Fixed")).toBeInTheDocument();
  });

  it("disables the location button when the draft is locked", () => {
    panel([addressItem()], { disabled: true });
    expect(screen.getByRole("button", { name: "Add your location" })).toBeDisabled();
  });
});
