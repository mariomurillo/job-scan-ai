import { render, screen, within } from "@testing-library/react";
import type { ScoreBreakdown } from "../../../api/types";
import ScoreBreakdownPanel from "../ScoreBreakdownPanel";

const breakdown: ScoreBreakdown = {
  engine_version: "1.1.0",
  taxonomy_version: "t",
  components: [
    { key: "hard_skills", weight: 0.5, score: 0.8, applicable: true },
    { key: "education", weight: 0.1, score: 0, applicable: false },
  ],
};

it("shows Not applicable instead of 0 for a component that does not apply", () => {
  render(<ScoreBreakdownPanel breakdown={breakdown} />);
  const row = screen.getByRole("row", { name: /education/i });
  expect(within(row).getByText("Not applicable")).toBeInTheDocument();
  expect(within(row).queryByText("0%")).toBeNull();
  expect(within(screen.getByRole("row", { name: /hard skills/i })).getByText("80%")).toBeInTheDocument();
});
