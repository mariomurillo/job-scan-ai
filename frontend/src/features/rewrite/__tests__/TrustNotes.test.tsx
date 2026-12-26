import { screen } from "@testing-library/react";
import { setupServer } from "msw/node";
import { resetRewriteMock, rewriteHandlers, seedRewriteMock } from "../../../mocks/rewriteHandlers";
import { userCaseRewrite } from "../../../mocks/rewriteReportFixtures";
import { renderRewrite } from "./helpers";

const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

describe("trust warnings about promoted jobs", () => {
  it("shows both notes on the review page", async () => {
    const rw = userCaseRewrite();
    rw.trust.warnings = [
      { code: "experience_promoted", message: "x" },
      { code: "experience_not_promoted", message: "y" },
    ];
    seedRewriteMock(rw);
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByTestId("trust-note-experience_promoted")).toHaveTextContent(/not Experience/);
    expect(screen.getByTestId("trust-note-experience_not_promoted")).toHaveTextContent(/Experience heading/);
  });

  it("shows nothing for the other warnings", async () => {
    const rw = userCaseRewrite();
    rw.trust.warnings = [{ code: "no_summary", message: "z" }];
    seedRewriteMock(rw);
    renderRewrite("/rewrites/rw-1");
    await screen.findByText(/Review your improved CV/);
    expect(screen.queryByTestId("trust-note-no_summary")).toBeNull();
  });
});
