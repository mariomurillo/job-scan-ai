import { screen } from "@testing-library/react";
import { http } from "msw";
import { setupServer } from "msw/node";
import { handlers, resetMockState } from "../../../mocks/handlers";
import { blockedEligibility } from "../../../mocks/rewriteFixtures";
import { sampleReport } from "../../../mocks/fixtures";
import { renderReport } from "../../../testUtils";

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  resetMockState();
});
afterAll(() => server.close());

describe("report entry point", () => {
  it("shows the action only when eligible", async () => {
    renderReport(sampleReport.id);
    const link = await screen.findByRole("link", { name: "Generate improved CV" });
    expect(link).toHaveAttribute("href", `/scans/${sampleReport.id}/rewrite`);
  });

  it("not eligible: no action, an explanation link instead", async () => {
    server.use(http.get("/api/v1/scans/:id/rewrite/eligibility", () => Response.json(blockedEligibility)));
    renderReport(sampleReport.id);
    expect(await screen.findByRole("link", { name: "An improved CV is not available for this scan." })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Generate improved CV" })).toBeNull();
  });
});
