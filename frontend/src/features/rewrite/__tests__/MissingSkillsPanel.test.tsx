import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mixedGaps, needsEntryFact, sampleRewrite } from "../../../mocks/rewriteFixtures";
import type { Gap, ImpliedSkill, UserFact } from "../../../api/rewriteTypes";
import MissingSkillsPanel from "../MissingSkillsPanel";

const limit = { current: 10, default: 10, hard_max: 50 };
type P = Partial<Parameters<typeof MissingSkillsPanel>[0]>;

function panel(over: P = {}) {
  const onHave = vi.fn();
  const qc = new QueryClient();
  render(
    <QueryClientProvider client={qc}>
      <MissingSkillsPanel rid="rw-1" gaps={mixedGaps} implied={[]} facts={[]} limit={limit} hasEntries disabled={false} onHave={onHave} {...over} />
    </QueryClientProvider>,
  );
  return onHave;
}
const facts = (n: number): UserFact[] => Array.from({ length: n }, (_, i) => ({ ...needsEntryFact, id: `u${i}`, needs_entry: false, entry_ids: ["e1"] }));

describe("MissingSkillsPanel", () => {
  it("groups by category with counts and a labelled region", () => {
    panel();
    const region = screen.getByRole("region", { name: "Missing skills you may have" });
    expect(within(region).getByRole("heading", { level: 3, name: "Hard skills (3)" })).toBeInTheDocument();
    expect(within(region).getByRole("heading", { level: 3, name: "Soft skills (1)" })).toBeInTheDocument();
    expect(within(region).getByRole("heading", { level: 3, name: "Other keywords from the posting (1)" })).toBeInTheDocument();
    expect(within(region).getAllByText(/not a skill you can confirm/)).toHaveLength(1);
    expect(within(region).getByText(/Don't see a job\?/)).toBeInTheDocument();
  });

  it("lists required skills first, then by importance", () => {
    panel();
    const hard = screen.getByRole("list", { name: "Hard skills (3)" });
    const names = within(hard).getAllByRole("listitem").map((li) => li.getAttribute("data-gap"));
    expect(names).toEqual(["terraform", "jpa/hibernate", "query optimization"]);
    expect(within(hard).getByText("Required")).toBeInTheDocument();
  });

  it("offers a button for hard and soft skills but never for other keywords", async () => {
    const onHave = panel();
    const other = screen.getByRole("list", { name: /Other keywords/ });
    expect(within(other).queryByRole("button")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "I have used this: Knowledge sharing" }));
    expect(onHave).toHaveBeenCalledWith(expect.objectContaining({ canonical: "knowledge sharing" }));
  });

  it("shows a hard gap with no allowed target without a button", () => {
    const g: Gap = { ...mixedGaps[0]!, canonical: "x", display: "Xyz", allowed_targets: [], fact_eligible: false };
    panel({ gaps: [g] });
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("This one can't be added from here.")).toBeInTheDocument();
  });

  it("keeps the rejected implied line", () => {
    const rj = { canonical: "terraform", display: "Terraform", importance: 1, change_id: "c", status: "rejected", evidence: { kind: "implied", spans: [], chain: [], anchor: "docker" } } as ImpliedSkill;
    panel({ implied: [rj] });
    expect(screen.getByText("Implied by docker, rejected by you")).toBeInTheDocument();
  });

  it("disables every button when disabled", () => {
    panel({ disabled: true });
    expect(screen.getAllByRole("button").every((b) => (b as HTMLButtonElement).disabled)).toBe(true);
  });

  it("without entries shows a note and disabled buttons", () => {
    panel({ hasEntries: false });
    expect(screen.getByRole("note")).toHaveTextContent(/could not find any job entries/);
    expect(screen.getByRole("button", { name: "I have used this: Terraform" })).toBeDisabled();
  });

  it("at the limit disables buttons and reuses FactsLimitNotice", () => {
    panel({ facts: facts(10) });
    expect(screen.getByRole("button", { name: "I have used this: Terraform" })).toBeDisabled();
    expect(screen.getByTestId("facts-limit-notice")).toBeInTheDocument();
  });

  it("announces the counter with role=status", () => {
    panel({ facts: facts(2) });
    const s = screen.getAllByRole("status")[0]!;
    expect(s).toHaveTextContent("2 of 10 added");
    expect(s).toHaveAttribute("aria-live", "polite");
  });

  it("shows the no-gaps text", () => {
    panel({ gaps: [] });
    expect(screen.getByText("No missing requirements.")).toBeInTheDocument();
    expect(sampleRewrite().gaps).toHaveLength(1);
  });
});
