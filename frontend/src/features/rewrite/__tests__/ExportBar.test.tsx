import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { sampleRewrite } from "../../../mocks/rewriteFixtures";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { apiErr, renderRewrite } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

/** A draft whose changes are all decided. */
function reviewed(over: Parameters<typeof sampleRewrite>[0] = {}) {
  const rw = sampleRewrite(over);
  rw.changes = rw.changes.map((c) => ({ ...c, decision: "rejected" as const }));
  rw.implied = rw.implied.map((i) => ({ ...i, status: "rejected" as const }));
  return rw;
}
const serve = (rw: ReturnType<typeof sampleRewrite>) => server.use(http.get(`${B}/rewrites/:rid`, () => Response.json(rw)));

describe("export and apply", () => {
  it("is disabled with an accessible reason while changes are pending", async () => {
    renderRewrite("/rewrites/rw-1");
    const docx = await screen.findByRole("button", { name: "Download DOCX" });
    expect(docx).toBeDisabled();
    expect(docx).toHaveAccessibleDescription("Review 3 remaining changes");
    expect(screen.getByRole("button", { name: "Save and re-scan" })).toBeDisabled();
  });

  it("downloads DOCX once everything is reviewed", async () => {
    let url = "";
    serve(reviewed());
    server.use(
      http.post(`${B}/rewrites/:rid/export`, ({ request }) => {
        url = request.url;
        return new Response("x", { headers: { "Content-Disposition": 'attachment; filename="resume-tailored-abc.docx"' } });
      }),
    );
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Download DOCX" }));
    expect(await screen.findByText("Downloaded resume-tailored-abc.docx")).toBeInTheDocument();
    expect(url).toContain("format=docx");
  });

  it("501 pdf_unavailable disables the PDF button with the reason", async () => {
    serve(reviewed());
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "PDF" }));
    expect(await screen.findByText(/PDF export is not installed/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "PDF" })).toBeDisabled();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it.each([
    ["review_incomplete", 409, /Review every change/],
    ["rewrite_outdated", 409, /out of date/],
    ["rewrite_failed_verification", 422, /failed verification/],
    ["pdf_charset_unsupported", 422, /Use DOCX/],
    ["export_too_large", 413, /too large/],
    ["export_unavailable", 422, /cannot be exported/],
    ["rate_limited", 429, /Too many attempts/],
    ["network_error", 500, /server could not complete/],
  ])("export error %s is shown", async (code, status, text) => {
    serve(reviewed());
    server.use(http.post(`${B}/rewrites/:rid/export`, () => apiErr(status, code)));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Text" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
  });

  it("apply navigates to the new scan", async () => {
    serve(reviewed());
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Save and re-scan" }));
    expect(await screen.findByTestId("where")).toHaveTextContent("/scans/scan-2");
  });

  it("apply errors: rewrite_locked", async () => {
    serve(reviewed());
    server.use(http.post(`${B}/rewrites/:rid/apply`, () => apiErr(409, "rewrite_locked")));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Save and re-scan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/already applied/);
  });

  it("ExportConfirm appears only with accepted implications or user facts", async () => {
    const rw = reviewed();
    rw.implied = rw.implied.map((i) => ({ ...i, status: "accepted" as const }));
    serve(rw);
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Save and re-scan" }));
    const dlg = await screen.findByRole("dialog");
    expect(within(dlg).getByText(/1 implied skill and 0 statements/)).toBeInTheDocument();
    await userEvent.click(within(dlg).getByRole("button", { name: "Go back" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save and re-scan" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Confirm and continue" }));
    expect(await screen.findByTestId("where")).toHaveTextContent("/scans/scan-2");
  });

  it("ExportConfirm lists each added fact with the experience it belongs to", async () => {
    const rw = reviewed();
    rw.user_facts = [
      { id: "u1", canonical: "terraform", display: "Terraform", target: "skills", entry_ids: ["e1", "e2"], statement: null, attested: true, created_at: "t", has_number: false, needs_entry: false },
      { id: "u2", canonical: "jpa", display: "JPA", target: "bullet", entry_ids: ["gone"], statement: "Tuned JPA queries for reports", attested: true, created_at: "t", has_number: false, needs_entry: false },
    ];
    serve(rw);
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Save and re-scan" }));
    const dlg = await screen.findByRole("dialog");
    expect(within(dlg).getByText(/Terraform — Used at: Data Analyst.*; Support Engineer/)).toBeInTheDocument();
    expect(within(dlg).getByText(/Tuned JPA queries for reports — Used at: an entry that is no longer/)).toBeInTheDocument();
  });

  it("no ExportConfirm when nothing was implied or added", async () => {
    serve(reviewed());
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Text" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("outdated draft offers regenerate and blocks decisions", async () => {
    serve(sampleRewrite({ warnings: ["rewrite_outdated"] }));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByText("This draft is out of date")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Accept all" })).toBeDisabled();
    server.resetHandlers();
    await userEvent.click(screen.getByRole("button", { name: "Regenerate draft" }));
    await screen.findByText(/2 of 2 to review/);
    expect(screen.queryByText("This draft is out of date")).toBeNull();
  });

  it("server rewrite_outdated on a decision shows the regenerate flow", async () => {
    server.use(http.patch(`${B}/rewrites/:rid`, () => apiErr(409, "rewrite_outdated")));
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Accept all" }));
    expect(await screen.findByRole("button", { name: "Regenerate draft" })).toBeInTheDocument();
  });

  it("applied draft is locked and links to the tailored scan", async () => {
    serve(reviewed({ status: "applied", applied_scan_id: "scan-9" }));
    renderRewrite("/rewrites/rw-1");
    expect(await screen.findByRole("link", { name: "View the tailored scan" })).toHaveAttribute("href", "/scans/scan-9");
    expect(screen.getByRole("button", { name: "Download DOCX" })).toBeDisabled();
  });

  it("deletes the draft after confirmation and returns to the report", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderRewrite("/rewrites/rw-1");
    await userEvent.click(await screen.findByRole("button", { name: "Delete draft" }));
    expect(await screen.findByTestId("where")).toHaveTextContent("/scans/scan-1");
  });

  it("shows a load error for a missing draft", async () => {
    server.use(http.get(`${B}/rewrites/:rid`, () => apiErr(404, "not_found")));
    renderRewrite("/rewrites/nope");
    expect(await screen.findByRole("alert")).toHaveTextContent(/not found/);
  });
});
