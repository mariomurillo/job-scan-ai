import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { blockedEligibility } from "../../../mocks/rewriteFixtures";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { apiErr, renderRewrite } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

describe("StartPanel", () => {
  it("eligible: shows the promise and options, no AI controls, and generates", async () => {
    let body: unknown;
    server.use(
      http.post(`${B}/scans/:id/rewrite`, async ({ request }) => {
        body = await request.json();
        return Response.json((await import("../../../mocks/rewriteFixtures")).sampleRewrite(), { status: 201 });
      }),
    );
    renderRewrite("/scans/scan-1/rewrite");
    expect(await screen.findByText(/We only use what is already in your resume/)).toBeInTheDocument();
    expect(screen.queryByText(/AI/)).toBeNull();
    expect(screen.getByLabelText(/Shorten the resume/)).not.toBeChecked();
    expect(screen.getByLabelText(/Suggest skills implied/)).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    await screen.findByText("Review your improved CV");
    expect(body).toMatchObject({ use_llm: false, options: { page_size: "A4", condense: false } });
  });

  it("not eligible: shows blockers and no generate button", async () => {
    server.use(http.get(`${B}/scans/:id/rewrite/eligibility`, () => Response.json(blockedEligibility)));
    renderRewrite("/scans/scan-1/rewrite");
    expect(await screen.findByText("We can't safely rebuild this resume")).toBeInTheDocument();
    expect(screen.getByText("We could not find your work experience section.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Generate" })).toBeNull();
    expect(screen.getByRole("link", { name: "Paste your resume as text" })).toHaveAttribute("href", "/?from=scan-1");
    expect(screen.getByRole("link", { name: "Upload a one-column DOCX" })).toBeInTheDocument();
  });

  it("unsupported language offers only the English upload", async () => {
    const e = { ...blockedEligibility, trust: { ...blockedEligibility.trust, blockers: [{ code: "unsupported_language", message: "x" }] } };
    server.use(http.get(`${B}/scans/:id/rewrite/eligibility`, () => Response.json(e)));
    renderRewrite("/scans/scan-1/rewrite");
    expect(await screen.findByText("Tailored resumes are only available for resumes written in English.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload an English version" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Paste your resume as text" })).toBeNull();
  });

  it.each([
    ["rewrite_not_trustworthy", 422, /cannot be rewritten reliably/],
    ["rewrite_failed_verification", 422, /failed verification/],
    ["resume_too_long_for_rewrite", 422, /too long/],
    ["resume_reparse_failed", 422, /could not be read again/],
    ["resume_source_missing", 422, /no longer available/],
    ["llm_rewrite_unavailable", 422, /AI wording is not available/],
    ["rate_limited", 429, /Too many attempts/],
    ["forbidden_origin", 403, /another origin/],
  ])("generate error %s is shown", async (code, status, text) => {
    server.use(http.post(`${B}/scans/:id/rewrite`, () => apiErr(status, code, { blockers: ["no_experience_section"] })));
    renderRewrite("/scans/scan-1/rewrite");
    await userEvent.click(await screen.findByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
  });

  it("lists existing drafts", async () => {
    server.use(
      http.get(`${B}/scans/:id/rewrites`, () =>
        Response.json({ items: [{ id: "rw-9", scan_id: "scan-1", status: "draft", engine: "d", created_at: "2026-12-01T00:00:00Z", updated_at: "2026-12-01T00:00:00Z", before: 1, after_accepted: 1, after_all: 2, pending: 3, applied_scan_id: null }] }),
      ),
    );
    renderRewrite("/scans/scan-1/rewrite");
    expect(await screen.findByRole("link", { name: "Open draft" })).toHaveAttribute("href", "/rewrites/rw-9");
  });
});
