import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import type { ScanSummary } from "../../../api/types";
import HistoryPage from "../../../pages/HistoryPage";

const B = "/api/v1";
const mk = (i: number, over: Partial<ScanSummary> = {}): ScanSummary => ({
  id: `s${i}`,
  created_at: "2026-01-30T10:00:00Z",
  job_title: `Job ${i}`,
  company: "Acme",
  match_rate: [30, 60, 85][i % 3]!,
  band: (["low", "medium", "high"] as const)[i % 3]!,
  status: "saved",
  resume_id: "r",
  resume_name: "cv.pdf",
  parent_scan_id: null,
  ...over,
});

let all: ScanSummary[] = [];
let listUrls: URL[] = [];
let patchBody: unknown = null;
let patchFails = false;

const server = setupServer(
  http.get(`${B}/scans/stats`, () =>
    HttpResponse.json({
      total: all.length,
      average_match_rate: 60,
      best_match_rate: 85,
      by_status: { saved: 0, applied: 0, interviewing: 0, offer: 0, rejected: 0 },
      by_band: { low: 1, medium: 1, high: 1 },
    }),
  ),
  http.get(`${B}/scans/:id/lineage`, () => HttpResponse.json({ items: [] })),
  http.get(`${B}/scans`, ({ request }) => {
    const u = new URL(request.url);
    listUrls.push(u);
    const off = Number(u.searchParams.get("offset") ?? 0);
    const lim = Number(u.searchParams.get("limit") ?? 20);
    return HttpResponse.json({ items: all.slice(off, off + lim), total: all.length });
  }),
  http.patch(`${B}/scans/:id`, async ({ request }) => {
    patchBody = await request.json();
    if (patchFails) return HttpResponse.json({ error: { code: "x", message: "boom" } }, { status: 500 });
    return HttpResponse.json({ id: "s0", status: "applied" });
  }),
  http.delete(`${B}/scans/:id`, ({ params }) => {
    all = all.filter((s) => s.id !== params.id);
    return new HttpResponse(null, { status: 204 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => {
  all = [];
  listUrls = [];
  patchBody = null;
  patchFails = false;
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function Loc() {
  const l = useLocation();
  return <div data-testid="loc">{l.pathname + l.search}</div>;
}

function renderPage(url = "/history") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Loc />
        <Routes>
          <Route path="/history" element={<HistoryPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("lists rows with band badges", async () => {
  all = [mk(0), mk(1), mk(2)];
  renderPage();
  const badges = await screen.findAllByTestId("band-badge");
  expect(badges.map((b) => b.getAttribute("data-band"))).toEqual(["low", "medium", "high"]);
  expect(screen.getByText("Job 1")).toBeInTheDocument();
});

test("status change sends PATCH and reverts on 500", async () => {
  all = [mk(0)];
  const user = userEvent.setup();
  renderPage();
  const sel = await screen.findByRole("combobox", { name: "Status for Job 0" });
  await user.selectOptions(sel, "applied");
  await waitFor(() => expect(patchBody).toEqual({ status: "applied" }));
  patchFails = true;
  await user.selectOptions(sel, "offer");
  await screen.findByRole("alert");
  expect(sel).toHaveValue("applied");
});

test("search updates ?q= after debounce with a single request", async () => {
  all = [mk(0)];
  const user = userEvent.setup();
  renderPage();
  await screen.findByText("Job 0");
  listUrls = [];
  await user.type(screen.getByLabelText("Search scans"), "acme");
  await waitFor(() => expect(screen.getByTestId("loc").textContent).toContain("q=acme"));
  await waitFor(() => expect(listUrls.length).toBe(1));
  expect(listUrls[0]!.searchParams.get("q")).toBe("acme");
});

test("pagination text and offset", async () => {
  all = Array.from({ length: 57 }, (_, i) => mk(i));
  renderPage("/history?page=2");
  expect(await screen.findByText("Showing 21-40 of 57")).toBeInTheDocument();
  expect(listUrls[listUrls.length - 1]!.searchParams.get("offset")).toBe("20");
});

test("deleting the only row of the last page goes back one page", async () => {
  all = Array.from({ length: 41 }, (_, i) => mk(i));
  const user = userEvent.setup();
  renderPage("/history?page=3");
  await user.click(await screen.findByRole("button", { name: "Delete Job 40" }));
  expect(screen.getByText("Delete this scan? This cannot be undone.")).toBeInTheDocument();
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(screen.getByTestId("loc").textContent).toBe("/history?page=2"));
  expect(await screen.findByText("Showing 21-40 of 40")).toBeInTheDocument();
});

test("empty states", async () => {
  renderPage();
  expect(await screen.findByText("Run your first scan")).toBeInTheDocument();
});

test("empty with filters shows clear filters", async () => {
  const user = userEvent.setup();
  renderPage("/history?status=offer");
  expect(await screen.findByText("No scans match your filters")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(await screen.findByText("Run your first scan")).toBeInTheDocument();
  expect(screen.getByTestId("loc").textContent).toBe("/history");
});
