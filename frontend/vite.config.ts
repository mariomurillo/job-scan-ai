/// <reference types="vitest" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/mocks/**",
        "src/**/__tests__/**",
        "src/**/*.test.*",
        "src/main.tsx",
        "src/vite-env.d.ts",
        "src/setupTests.ts",
        "src/testUtils.tsx",
      ],
      thresholds: { lines: 75 },
    },
  },
});
