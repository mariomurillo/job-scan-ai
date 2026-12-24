import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { handlers, resetMockState } from "../../../mocks/handlers";
import { sampleReport } from "../../../mocks/fixtures";
import { renderReport } from "../../../testUtils";
import type { ScanReport } from "../../../api/types";
import { LlmNotice, LlmPill } from "../LlmBadge";
import { llmInfo } from "../selectors";

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => resetMockState());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const withWarnings = (warnings: string[]): ScanReport => ({ ...sampleReport, warnings });

it("llmInfo covers every combination", () => {
  expect(llmInfo(withWarnings([]))).toBeNull();
  expect(llmInfo(withWarnings(["scanned_pdf"]))).toBeNull();
  expect(llmInfo(withWarnings(["llm:gemini"]))).toEqual({ state: "used", provider: "gemini" });
  expect(llmInfo(withWarnings(["llm_unavailable"]))).toEqual({ state: "unavailable" });
  expect(llmInfo(withWarnings(["llm_not_configured"]))).toEqual({ state: "not_configured" });
  expect(llmInfo(withWarnings(["llm_unavailable", "llm:openai"]))).toEqual({ state: "used", provider: "openai" });
});

it("pill shows the provider label with fallback to the id", () => {
  const { rerender } = render(<LlmPill info={{ state: "used", provider: "anthropic" }} />);
  expect(screen.getByText("AI-assisted · Claude")).toBeInTheDocument();
  rerender(<LlmPill info={{ state: "used", provider: "newprov" }} />);
  expect(screen.getByText("AI-assisted · newprov")).toBeInTheDocument();
  rerender(<LlmPill info={null} />);
  expect(screen.queryByText(/AI-assisted/)).toBeNull();
});

it("notice links to settings", () => {
  render(
    <MemoryRouter>
      <ul>
        <LlmNotice info={{ state: "not_configured" }} />
      </ul>
    </MemoryRouter>,
  );
  expect(screen.getByText(/not fully set up/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", "/settings");
});

it("report shows pills and never the raw code", async () => {
  server.use(http.get("/api/v1/scans/:id", () => HttpResponse.json(withWarnings(["llm:gemini", "scanned_pdf"]))));
  renderReport(sampleReport.id);
  expect(await screen.findAllByText("AI-assisted · Gemini")).toHaveLength(2);
  expect(screen.queryByText("llm:gemini")).toBeNull();
  expect(screen.getByText("Some pages had no readable text.")).toBeInTheDocument();
});

it("report shows unavailable warning without pill", async () => {
  server.use(http.get("/api/v1/scans/:id", () => HttpResponse.json(withWarnings(["llm_unavailable"]))));
  renderReport(sampleReport.id);
  expect(await screen.findByText(/AI skill extraction was unavailable/)).toBeInTheDocument();
  expect(screen.queryByText(/AI-assisted/)).toBeNull();
  expect(screen.queryByText("llm_unavailable")).toBeNull();
});
