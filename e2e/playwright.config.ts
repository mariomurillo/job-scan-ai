import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// When E2E_BASE_URL is set, the stack (e.g. docker compose) is already running.
const external = process.env.E2E_BASE_URL;
const frontendPort = process.env.E2E_FRONTEND_PORT ?? "5173";
const baseURL = external ?? `http://127.0.0.1:${frontendPort}`;
const dataDir = mkdtempSync(join(tmpdir(), "resumatch-e2e-"));
const backendPort = process.env.E2E_BACKEND_PORT ?? "8000";
const fakePort = process.env.FAKE_LLM_PORT ?? "8791";
const browserChannel = process.env.E2E_BROWSER_CHANNEL;

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { browserName: "chromium", channel: browserChannel } }],
  webServer: external
    ? undefined
    : [
        {
          command: `../backend/.venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port ${backendPort}`,
          cwd: "../backend",
          url: `http://127.0.0.1:${backendPort}/api/v1/health`,
          // The key reaches the backend only through its environment, like a real install.
          env: {
            RESUMATCH_DATA_DIR: dataDir,
            RESUMATCH_CORS_ORIGINS: JSON.stringify([baseURL, `http://localhost:${frontendPort}`]),
            RESUMATCH_COMPAT_API_KEY: "e2e-good-key-0001",
            // The suite creates and exports many drafts per minute; the default is 10.
            RESUMATCH_REWRITE_RATE_LIMIT: "1000",
          },
          reuseExistingServer: false,
          timeout: 60_000,
        },
        {
          command: `npm run dev -- --host 127.0.0.1 --port ${frontendPort} --strictPort`,
          cwd: "../frontend",
          url: baseURL,
          env: { VITE_USE_MOCKS: "0", VITE_API_TARGET: `http://127.0.0.1:${backendPort}` },
          reuseExistingServer: false,
          timeout: 60_000,
        },
        {
          command: "node fake-provider/server.mjs",
          cwd: ".",
          url: `http://127.0.0.1:${fakePort}/__calls`,
          env: { FAKE_LLM_PORT: fakePort },
          reuseExistingServer: false,
          timeout: 15_000,
        },
      ],
});
