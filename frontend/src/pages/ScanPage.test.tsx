import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { handlers, resetMockState } from "../mocks/handlers";
import { sampleReport } from "../mocks/fixtures";
import { renderScan } from "../testUtils";
import { DRAFT_KEY } from "./scanForm";

const server = setupServer(...handlers);
const calls: string[] = [];
let lastScanBody: Record<string, unknown> | null = null;

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => {
  calls.length = 0;
  lastScanBody = null;
  sessionStorage.clear();
  resetMockState();
  server.events.on("request:start", ({ request }) => {
    if (new URL(request.url).pathname.match(/\/(resumes|scans)$/) && request.method === "POST") {
      calls.push(new URL(request.url).pathname);
    }
  });
});
afterEach(() => {
  server.resetHandlers();
  server.events.removeAllListeners();
});
afterAll(() => server.close());

const JD = "x".repeat(150);
const scanBtn = () => screen.getByRole("button", { name: "Scan" });

async function selectSaved(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("tab", { name: "Saved" }));
  await user.click(await screen.findByRole("radio"));
}

test("Scan disabled initially, enabled after saved resume + JD", async () => {
  const user = userEvent.setup();
  renderScan();
  expect(scanBtn()).toBeDisabled();
  await selectSaved(user);
  await user.type(screen.getByLabelText("Job description text"), JD);
  expect(scanBtn()).toBeEnabled();
});

test("uploading pdf posts multipart and shows summary", async () => {
  const user = userEvent.setup();
  renderScan();
  const file = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });
  await user.upload(screen.getByTestId("file-input"), file);
  expect(await screen.findByText(/resume\.pdf.*600 words/, {}, { timeout: 5000 })).toBeInTheDocument();
  expect(calls).toEqual(["/api/v1/resumes"]);
});

test("txt file rejected client side without network", async () => {
  const user = userEvent.setup({ applyAccept: false });
  renderScan();
  await user.upload(screen.getByTestId("file-input"), new File(["hi"], "a.txt", { type: "text/plain" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Only .pdf and .docx");
  expect(calls).toEqual([]);
});

test("oversized file rejected client side", async () => {
  const user = userEvent.setup();
  renderScan();
  await screen.findByTestId("file-input");
  await waitFor(() => expect(true).toBe(true));
  const big = new File(["a"], "big.pdf", { type: "application/pdf" });
  Object.defineProperty(big, "size", { value: 6 * 1024 * 1024 });
  await user.upload(screen.getByTestId("file-input"), big);
  expect(await screen.findByRole("alert")).toHaveTextContent("5 MB");
  expect(calls).toEqual([]);
});

test("paste mode makes two calls in order and navigates", async () => {
  const user = userEvent.setup();
  renderScan();
  await user.click(screen.getByRole("tab", { name: "Paste text" }));
  await user.type(screen.getByLabelText("Resume text"), "word ".repeat(50));
  await user.type(screen.getByLabelText("Job description text"), JD);
  await user.click(scanBtn());
  await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/^\/scans\/scan-/));
  expect(calls).toEqual(["/api/v1/resumes", "/api/v1/scans"]);
});

test("422 scanned_pdf shows under resume card, JD intact", async () => {
  server.use(
    http.post("*/api/v1/scans", () =>
      HttpResponse.json({ error: { code: "scanned_pdf", message: "m", field: "resume_file" } }, { status: 422 }),
    ),
  );
  const user = userEvent.setup();
  renderScan();
  await selectSaved(user);
  await user.type(screen.getByLabelText("Job description text"), JD);
  await user.click(scanBtn());
  expect(await screen.findByText(/no extractable text/)).toBeInTheDocument();
  expect(screen.getByLabelText("Job description text")).toHaveValue(JD);
});

test("422 job_text_too_short shows under JD", async () => {
  server.use(
    http.post("*/api/v1/scans", () =>
      HttpResponse.json({ error: { code: "job_text_too_short", message: "m", field: "job_text" } }, { status: 422 }),
    ),
  );
  const user = userEvent.setup();
  renderScan();
  await selectSaved(user);
  await user.type(screen.getByLabelText("Job description text"), JD);
  await user.click(scanBtn());
  expect(await screen.findByText("The job description is too short.")).toBeInTheDocument();
});

test("network failure shows banner with retry", async () => {
  server.use(http.post("*/api/v1/scans", () => HttpResponse.error()));
  const user = userEvent.setup();
  renderScan();
  await selectSaved(user);
  await user.type(screen.getByLabelText("Job description text"), JD);
  await user.click(scanBtn());
  expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();
});

test("?from= preloads and sends parent_scan_id", async () => {
  server.use(
    http.get("*/api/v1/scans/abc", () =>
      HttpResponse.json({ ...sampleReport, id: "abc", job_text: JD, job_title: "Dev", company: "Co" }),
    ),
    http.post("*/api/v1/scans", async ({ request }) => {
      lastScanBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ ...sampleReport, id: "new1" }, { status: 201 });
    }),
  );
  const user = userEvent.setup();
  renderScan("/?from=abc");
  await waitFor(() => expect(screen.getByLabelText("Job description text")).toHaveValue(JD));
  expect(screen.getByLabelText("Job title (optional)")).toHaveValue("Dev");
  await user.click(scanBtn());
  await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/scans/new1"));
  expect(lastScanBody).toMatchObject({ parent_scan_id: "abc", resume_id: "res-1" });
});

test("draft survives remount", async () => {
  const user = userEvent.setup();
  const first = renderScan();
  await user.type(screen.getByLabelText("Job description text"), "hello draft");
  await waitFor(() => expect(sessionStorage.getItem(DRAFT_KEY)).toContain("hello draft"));
  first.unmount();
  renderScan();
  expect(screen.getByLabelText("Job description text")).toHaveValue("hello draft");
});
