import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { handlers, resetMockState } from "../../../mocks/handlers";
import { sampleReport } from "../../../mocks/fixtures";
import { renderReport } from "../../../testUtils";
import ScoreGauge from "../ScoreGauge";
import { render } from "@testing-library/react";

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => resetMockState());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const ID = sampleReport.id;

it("gauge aria label and band", () => {
  const { container } = render(<ScoreGauge matchRate={62} band="medium" />);
  expect(screen.getByRole("img", { name: "Match rate 62 percent" })).toBeInTheDocument();
  expect(container.querySelector(".gauge-medium")).not.toBeNull();
});

it("renders sections and 404", async () => {
  renderReport(ID);
  expect(await screen.findByRole("heading", { name: "Senior Data Analyst" })).toBeInTheDocument();
  for (const n of ["Searchability", "Hard skills", "Soft skills", "Recruiter tips", "Formatting"]) {
    expect(screen.getAllByText(n).length).toBeGreaterThan(0);
  }
  expect(screen.getByText("Other keywords", { selector: "summary" })).toBeInTheDocument();
});

it("shows not found", async () => {
  renderReport("nope");
  expect(await screen.findByText("Scan not found")).toBeInTheDocument();
});

it("filter missing and exclude/restore", async () => {
  renderReport(ID);
  const hard = await screen.findByRole("region", { name: "Hard skills" });
  await userEvent.selectOptions(within(hard).getByLabelText("Filter skills"), "Missing");
  expect(within(hard).queryByRole("button", { name: "Exclude SQL" })).toBeNull();
  await userEvent.click(within(hard).getByRole("button", { name: "Exclude Tableau" }));
  expect(await within(hard).findByRole("button", { name: "Restore Tableau" })).toBeInTheDocument();
  await userEvent.click(within(hard).getByRole("button", { name: "Restore Tableau" }));
  expect(await within(hard).findByRole("button", { name: "Exclude Tableau" })).toBeInTheDocument();
});

it("reverts on 500", async () => {
  server.use(http.patch("/api/v1/scans/:id", () => HttpResponse.json({ error: { code: "x", message: "m" } }, { status: 500 })));
  renderReport(ID);
  const hard = await screen.findByRole("region", { name: "Hard skills" });
  await userEvent.click(within(hard).getByRole("button", { name: "Exclude Tableau" }));
  await waitFor(() => expect(within(hard).getByRole("alert")).toBeInTheDocument());
  expect(within(hard).getByRole("button", { name: "Exclude Tableau" })).toBeInTheDocument();
});

it("handles empty skills and checks", async () => {
  server.use(http.get("/api/v1/scans/:id", () => HttpResponse.json({ ...sampleReport, skills: [], checks: [], group_summary: [{ group: "formatting", total: 0, issues: 0 }] })));
  renderReport(ID);
  expect(await screen.findByText("No hard skills were detected in this job description.")).toBeInTheDocument();
  expect(screen.getByText("Upload a PDF or DOCX to check formatting")).toBeInTheDocument();
});

it("drawer highlights, closes on Escape and restores focus", async () => {
  const report = {
    ...sampleReport,
    resume_text: "SQL and sql here",
    job_text: "SQL a SQL b SQL c SQL",
    skills: sampleReport.skills.map((s) =>
      s.canonical === "sql" ? { ...s, resume_spans: [[0, 3], [8, 11]] as [number, number][], jd_spans: [[0, 3], [6, 9], [12, 15], [18, 21]] as [number, number][] } : s),
  };
  server.use(http.get("/api/v1/scans/:id", () => HttpResponse.json(report)));
  renderReport(ID);
  const btn = await screen.findByRole("button", { name: "SQL" });
  await userEvent.click(btn);
  const dlg = await screen.findByRole("dialog");
  expect(dlg.querySelectorAll("mark")).toHaveLength(2);
  expect(dlg.querySelectorAll("mark")[0]!.textContent).toBe("SQL");
  await userEvent.click(within(dlg).getByRole("tab", { name: "Job description" }));
  expect(dlg.querySelectorAll("mark")).toHaveLength(4);
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(btn).toHaveFocus();
});
