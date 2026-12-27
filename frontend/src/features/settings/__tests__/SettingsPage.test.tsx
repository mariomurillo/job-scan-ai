import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { handlers, resetMockState } from "../../../mocks/handlers";
import { initialLlmSettings, lastPut, setMockLlmSettings, setMockTestResult } from "../../../mocks/llmSettings";
import LlmNotice, { NOTICE_KEY } from "../../../pages/LlmNotice";
import SettingsPage from "../../../pages/SettingsPage";

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => {
  resetMockState();
  localStorage.clear();
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function wrap(ui: JSX.Element) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}
const renderSettings = () => wrap(<SettingsPage />);

test("none: banner, Disabled checked, help open, no key input", async () => {
  renderSettings();
  expect(await screen.findByRole("note")).toHaveTextContent("AI skill extraction is off");
  expect(screen.getByRole("radio", { name: "Disabled" })).toBeChecked();
  expect(screen.getByText("How to set up a key").closest("details")).toHaveAttribute("open");
  expect(document.querySelector("input[type=password]")).toBeNull();
  expect(screen.getAllByText(/RESUMATCH_ANTHROPIC_API_KEY/).length).toBeGreaterThan(0);
});

test("provider without key shows variable, restart note, enable disabled", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Anthropic Claude/ }));
  expect(screen.getAllByText("RESUMATCH_ANTHROPIC_API_KEY").length).toBeGreaterThan(0);
  expect(screen.getAllByText(/restart the app/).length).toBeGreaterThan(0);
  expect(screen.getByRole("button", { name: "Save and enable" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Test connection" })).toBeDisabled();
  expect(document.querySelector("input[type=password]")).toBeNull();
});

test("gemini flow: consent, test, enable", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  expect(screen.getByText(/Found in environment/)).toHaveTextContent("9f2a");
  const enable = screen.getByRole("button", { name: "Save and enable" });
  expect(enable).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: /job description text/ }));
  expect(enable).toBeEnabled();
  await user.click(enable);
  expect(await screen.findByText("Google Gemini is now enabled.")).toBeInTheDocument();
  expect(lastPut).toMatchObject({ provider: "gemini", target: "gemini", consent: true });
  const resumeConsent = screen.getByRole("checkbox", { name: /redacted resume text/ });
  expect(resumeConsent).not.toBeChecked();
  await user.click(resumeConsent);
  await user.click(screen.getByRole("button", { name: /^Save$/ }));
  expect(await screen.findByText("Settings saved.")).toBeInTheDocument();
  expect(lastPut).toMatchObject({ target: "gemini", resume_consent: true });
  await user.click(screen.getByRole("button", { name: "Test connection" }));
  expect(await screen.findByText(/Connected in 412 ms/)).toBeInTheDocument();
});

test("test connection failure is announced as alert", async () => {
  setMockTestResult({ ok: false, code: "auth_failed", message: "The provider rejected the key." });
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  await user.click(screen.getByRole("button", { name: "Test connection" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The provider rejected the key.");
});

test("server 409 consent_required shows an error", async () => {
  server.use(
    http.put("/api/v1/settings/llm", () =>
      HttpResponse.json({ error: { code: "consent_required", message: "x" } }, { status: 409 }),
    ),
  );
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  await user.click(screen.getByRole("checkbox", { name: /job description text/ }));
  await user.click(screen.getByRole("button", { name: "Save and enable" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/Confirm that you understand/);
});

test("locked fields are disabled", async () => {
  const s = initialLlmSettings();
  s.providers = s.providers.map((p) => (p.id === "gemini" ? { ...p, locked_fields: ["model"] } : p));
  setMockLlmSettings(s);
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  expect(screen.getByLabelText("Model")).toBeDisabled();
  expect(screen.getByText(/Set by an environment variable/)).toBeInTheDocument();
});

test("azure fields and base URL change clears consent", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Azure OpenAI/ }));
  expect(screen.getByLabelText("Deployment name")).toBeInTheDocument();
  expect(screen.getByLabelText("API version (optional)")).toBeInTheDocument();
  const url = screen.getByLabelText("Resource endpoint");
  await user.type(url, "https://x.openai.azure.com");
  const box = screen.getByRole("checkbox", { name: /job description text/ });
  const resume = screen.getByRole("checkbox", { name: /redacted resume text/ });
  await user.click(box);
  await user.click(resume);
  expect(box).toBeChecked();
  expect(resume).toBeChecked();
  await user.type(url, "/");
  expect(box).not.toBeChecked();
  expect(resume).not.toBeChecked();
});

test("ollama on host.docker.internal has no consent prompt", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Ollama/ }));
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.getByText("Runs on your own machine.")).toBeInTheDocument();
  const url = screen.getByLabelText("Base URL");
  await user.clear(url);
  await user.type(url, "http://host.docker.internal:11434");
  expect(screen.queryByRole("checkbox")).toBeNull();
});

describe("LlmNotice", () => {
  const setActive = (over: Record<string, unknown>) => {
    const s = initialLlmSettings();
    s.provider = "gemini";
    s.providers = s.providers.map((p) => (p.id === "gemini" ? { ...p, ...over } : p));
    setMockLlmSettings(s);
  };

  test("none: shows, dismisses and persists", async () => {
    const user = userEvent.setup();
    wrap(<LlmNotice />);
    expect(await screen.findByRole("link", { name: /Set it up in Settings/ })).toHaveAttribute("href", "/settings");
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("link")).toBeNull();
    expect(localStorage.getItem(NOTICE_KEY)).toBe("1");
  });

  test("not shown while meta loads", () => {
    wrap(<LlmNotice />);
    expect(screen.queryByRole("link")).toBeNull();
  });

  test("not ready, not dismissible", async () => {
    setActive({ usable: false });
    wrap(<LlmNotice />);
    expect(await screen.findByText(/selected but not ready/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dismiss" })).toBeNull();
  });

  test("remote usable names provider", async () => {
    setActive({ usable: true, consent: true });
    wrap(<LlmNotice />);
    expect(await screen.findByText(/sent to Google Gemini/)).toBeInTheDocument();
  });

  test("local active shows nothing", async () => {
    const s = initialLlmSettings();
    s.provider = "ollama";
    setMockLlmSettings(s);
    const { container } = wrap(<LlmNotice />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
    expect(within(container).queryByRole("link")).toBeNull();
  });
});

test("env-locked provider still allows granting and revoking resume_consent in UI", async () => {
  const s = initialLlmSettings();
  s.provider = "gemini";
  s.providers = s.providers.map((p) =>
    p.id === "gemini"
      ? { ...p, locked_fields: ["provider"], consent: true, resume_consent: false, usable: true }
      : p,
  );
  setMockLlmSettings(s);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const invalidateSpy = vi.spyOn(qc, "invalidateQueries");
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  const badges = await screen.findByLabelText("Active AI permissions");
  expect(badges).toHaveTextContent("Scan AI: Active");
  expect(badges).toHaveTextContent("Tailored CV AI: Permission required");

  const resumeConsent = screen.getByRole("checkbox", { name: /redacted resume text/ });
  expect(resumeConsent).toBeEnabled();
  await user.click(resumeConsent);
  await user.click(screen.getByRole("button", { name: /^Save$/ }));
  expect(await screen.findByText("Settings saved.")).toBeInTheDocument();
  expect(lastPut).toMatchObject({ target: "gemini", resume_consent: true });
  expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["rewrite-eligibility"] });
});

test("unchecking JD consent visually clears and disables resume_consent", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  const jdConsent = screen.getByRole("checkbox", { name: /job description text/ });
  const resumeConsent = screen.getByRole("checkbox", { name: /redacted resume text/ });

  expect(resumeConsent).toBeDisabled();
  await user.click(jdConsent);
  expect(resumeConsent).toBeEnabled();
  await user.click(resumeConsent);
  expect(resumeConsent).toBeChecked();

  await user.click(jdConsent);
  expect(resumeConsent).not.toBeChecked();
  expect(resumeConsent).toBeDisabled();
});

test("model dropdown selection submits exact model ID on save", async () => {
  const user = userEvent.setup();
  renderSettings();
  await user.click(await screen.findByRole("radio", { name: /Google Gemini/ }));
  const modelSelect = await screen.findByLabelText("Model");
  await user.selectOptions(modelSelect, "gemini-2.5-pro");
  await user.click(screen.getByRole("checkbox", { name: /job description text/ }));
  await user.click(screen.getByRole("button", { name: /^Save$/ }));
  expect(await screen.findByText("Settings saved.")).toBeInTheDocument();
  expect(lastPut).toMatchObject({ target: "gemini", model: "gemini-2.5-pro" });

  await user.click(screen.getByRole("radio", { name: /OpenRouter/ }));
  expect(await screen.findByRole("combobox", { name: "Model" })).toBeInTheDocument();
});
