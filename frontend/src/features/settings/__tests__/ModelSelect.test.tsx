import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { useState } from "react";
import { handlers, resetMockState } from "../../../mocks/handlers";
import { mockProviderModels } from "../../../mocks/llmSettings";
import ModelSelect, { type ModelSelectProps } from "../ModelSelect";

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => resetMockState());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function Controlled(props: Omit<ModelSelectProps, "onChange"> & { onChange?: (v: string) => void }) {
  const [val, setVal] = useState(props.value);
  return (
    <label>
      Model
      <ModelSelect
        {...props}
        value={val}
        onChange={(next) => {
          setVal(next);
          props.onChange?.(next);
        }}
      />
    </label>
  );
}

function renderSelect(props: Omit<ModelSelectProps, "onChange"> & { onChange?: (v: string) => void }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <Controlled {...props} />
    </QueryClientProvider>,
  );
}

test("gemini renders grouped select, shows reasoning note, calls onChange with model id", async () => {
  const user = userEvent.setup();
  const onChange = vi.fn();
  renderSelect({
    id: "model",
    providerId: "gemini",
    value: "gemini-2.5-flash",
    defaultModel: "gemini-2.5-flash",
    onChange,
  });

  const select = await screen.findByRole("combobox");
  expect(select.tagName).toBe("SELECT");
  expect(await screen.findByRole("option", { name: "Gemini 2.5 Flash" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Recommended" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Other models" })).toBeInTheDocument();
  expect(screen.queryByText(/Reasoning model/)).not.toBeInTheDocument();

  await user.selectOptions(select, "gemini-2.5-pro");
  expect(onChange).toHaveBeenCalledWith("gemini-2.5-pro");
  expect(screen.getByText(/Reasoning model — may use more output tokens/)).toBeInTheDocument();
});

test("Custom model ID switches to text input and Back to list returns to select", async () => {
  const user = userEvent.setup();
  const onChange = vi.fn();
  renderSelect({
    id: "model",
    providerId: "gemini",
    value: "gemini-2.5-flash",
    defaultModel: "gemini-2.5-flash",
    onChange,
  });

  const select = await screen.findByRole("combobox");
  await screen.findByRole("option", { name: "Custom model ID..." });
  await user.selectOptions(select, "__custom__");

  const input = screen.getByRole("textbox");
  expect(input).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Back to list" }));
  expect(screen.getByRole("combobox").tagName).toBe("SELECT");
});

test("openrouter renders searchable combobox that filters and selects via click or Enter", async () => {
  const user = userEvent.setup();
  const onChange = vi.fn();
  renderSelect({
    id: "model",
    providerId: "openrouter",
    value: "",
    defaultModel: null,
    onChange,
  });

  const input = await screen.findByRole("combobox");
  expect(input.tagName).toBe("INPUT");
  await user.click(input);
  await screen.findByRole("option", { name: /Claude Sonnet 4.5/ });

  await user.type(input, "claude");
  const claudeOpt = await screen.findByRole("option", { name: /Claude Sonnet 4.5/ });
  expect(screen.queryByRole("option", { name: /Gemini 2.5 Flash/ })).not.toBeInTheDocument();
  await user.click(claudeOpt);
  expect(onChange).toHaveBeenCalledWith("anthropic/claude-sonnet-4.5");

  await user.clear(input);
  await user.type(input, "gpt-4.1");
  await screen.findByRole("option", { name: /GPT-4.1 mini/ });
  await user.keyboard("{Enter}");
  expect(onChange).toHaveBeenLastCalledWith("openai/gpt-4.1-mini");
});

test("clicking Refresh models calls ?refresh=true and updates the list", async () => {
  const user = userEvent.setup();
  let sawRefresh = false;
  server.use(
    http.get("/api/v1/settings/llm/providers/openrouter/models", ({ request }) => {
      if (new URL(request.url).searchParams.get("refresh") === "true") {
        sawRefresh = true;
        return HttpResponse.json({
          ...mockProviderModels.openrouter,
          source: "live",
          models: [
            ...(mockProviderModels.openrouter?.models ?? []),
            {
              id: "meta-llama/llama-4-scout",
              label: "Meta: Llama 4 Scout",
              tier: "fast",
              recommended: false,
              supports_json_schema: true,
              is_reasoning: false,
              context_length: 131072,
            },
          ],
        });
      }
      return HttpResponse.json(mockProviderModels.openrouter);
    }),
  );

  renderSelect({
    id: "model",
    providerId: "openrouter",
    value: "",
    defaultModel: null,
  });

  const refreshBtn = await screen.findByRole("button", { name: "Refresh models" });
  await user.click(refreshBtn);

  await waitFor(() => expect(sawRefresh).toBe(true));
  expect(await screen.findByText("Loaded 4 models")).toBeInTheDocument();
});

test("disabled hides refresh button and unknown saved value renders as current", async () => {
  renderSelect({
    id: "model",
    providerId: "gemini",
    value: "legacy-custom-model",
    defaultModel: "gemini-2.5-flash",
    disabled: true,
  });

  const select = await screen.findByRole("combobox");
  expect(select).toBeDisabled();
  expect(await screen.findByRole("option", { name: "legacy-custom-model (current)" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Refresh models" })).not.toBeInTheDocument();
});
