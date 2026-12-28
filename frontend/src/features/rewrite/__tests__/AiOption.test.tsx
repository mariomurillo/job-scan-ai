import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { setupServer } from "msw/node";
import { sampleEligibility, sampleRewrite } from "../../../mocks/rewriteFixtures";
import { resetRewriteMock, rewriteHandlers } from "../../../mocks/rewriteHandlers";
import { renderRewrite } from "./helpers";

const B = "/api/v1";
const server = setupServer(...rewriteHandlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  resetRewriteMock();
});
afterAll(() => server.close());

const llm = (over: Partial<typeof sampleEligibility.llm>) => ({
  ...sampleEligibility,
  llm: { ...sampleEligibility.llm, available: true, ...over },
});

describe("AI wording option", () => {
  it("local provider: checked by default, no consent box, toggleable, sends use_llm true", async () => {
    let body: { use_llm?: boolean } = {};
    server.use(
      http.get(`${B}/scans/:id/rewrite/eligibility`, () =>
        Response.json(llm({ provider: "ollama", is_remote: false, resume_consent: false })),
      ),
      http.post(`${B}/scans/:id/rewrite`, async ({ request }) => {
        body = (await request.json()) as { use_llm?: boolean };
        return Response.json(sampleRewrite(), { status: 201 });
      }),
    );
    renderRewrite("/scans/scan-1/rewrite");
    const box = await screen.findByLabelText(/Improve the wording with AI/);
    expect(box).toBeChecked();
    expect(screen.getByText(/stays on this computer/)).toBeInTheDocument();
    expect(screen.queryByText(/I allow sending/)).toBeNull();
    expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();

    await userEvent.click(box);
    expect(box).not.toBeChecked();
    await userEvent.click(box);
    expect(box).toBeChecked();

    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    await screen.findByText("Review your improved CV");
    expect(body.use_llm).toBe(true);
  });

  it("consented remote provider: checked by default, Generate enabled, user can toggle off", async () => {
    let body: { use_llm?: boolean } = {};
    server.use(
      http.get(`${B}/scans/:id/rewrite/eligibility`, () =>
        Response.json(
          llm({ provider: "openrouter", is_remote: true, resume_consent: true, needs_resume_consent: false }),
        ),
      ),
      http.post(`${B}/scans/:id/rewrite`, async ({ request }) => {
        body = (await request.json()) as { use_llm?: boolean };
        return Response.json(sampleRewrite(), { status: 201 });
      }),
    );
    renderRewrite("/scans/scan-1/rewrite");
    const box = await screen.findByLabelText(/Improve the wording with AI/);
    expect(box).toBeChecked();
    expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();
    expect(screen.getByText(/bullet statements you added/)).toBeInTheDocument();

    await userEvent.click(box);
    expect(box).not.toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    await screen.findByText("Review your improved CV");
    expect(body.use_llm).toBe(false);
  });

  it("unconsented remote provider: unchecked by default, shows what is sent, blocks Generate until consent is given", async () => {
    let consent = false;
    server.use(
      http.get(`${B}/scans/:id/rewrite/eligibility`, () =>
        Response.json(llm({ provider: "gemini", is_remote: true, resume_consent: consent, needs_resume_consent: !consent, local_provider: "ollama" })),
      ),
      http.put(`${B}/settings/llm`, async ({ request }) => {
        const b = (await request.json()) as { resume_consent?: boolean; target?: string };
        expect(b.target).toBe("gemini");
        consent = !!b.resume_consent;
        return Response.json({ provider: "gemini", bound_local: true, providers: [] });
      }),
    );
    renderRewrite("/scans/scan-1/rewrite");
    const box = await screen.findByLabelText(/Improve the wording with AI/);
    expect(box).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();

    await userEvent.click(box);
    expect(screen.getByText(/never sent/)).toBeInTheDocument();
    expect(screen.getByText(/bullet statements you added/)).toBeInTheDocument();
    expect(screen.getByText(/local model available \(ollama\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate" })).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/I allow sending the text of my resume/));
    await vi_waitEnabled();
  });

  it("not available: no AI controls", async () => {
    renderRewrite("/scans/scan-1/rewrite");
    await screen.findByRole("button", { name: "Generate" });
    expect(screen.queryByLabelText(/Improve the wording with AI/)).toBeNull();
  });
});

async function vi_waitEnabled() {
  const { waitFor } = await import("@testing-library/react");
  await waitFor(() => expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled());
}
