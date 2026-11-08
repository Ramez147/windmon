import { defineConfig } from "@playwright/test";

const stackUrl = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "tests/e2e",
  outputDir: "test-results/artifacts",
  timeout: 60_000,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: stackUrl ?? "http://127.0.0.1:3000", trace: "off" },
  projects: [
    { name: "mocked", testMatch: "mocked.spec.ts" },
    { name: "stack", testMatch: "stack.spec.ts" },
  ],
  // Mocked runs intercept /api/v1 in the browser and only need the built frontend
  webServer: stackUrl
    ? undefined
    : {
        command: "npm run start",
        url: "http://127.0.0.1:3000/healthz",
        reuseExistingServer: true,
        timeout: 60_000,
      },
});
