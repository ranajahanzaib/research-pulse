import { defineConfig, devices } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const releasePath = resolve(process.cwd(), process.env.ATLAS_E2E_RELEASE_PATH ?? "test-results/e2e-release.json");
const visualDirectory = resolve(process.cwd(), process.env.ATLAS_E2E_ARTIFACT_DIR ?? "test-results/visual");
process.env.ATLAS_E2E_RELEASE_PATH = releasePath;
process.env.ATLAS_E2E_ARTIFACT_DIR = visualDirectory;
mkdirSync(visualDirectory, { recursive: true });

export default defineConfig({
  testDir: "./apps/web/e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "list" : "list",
  workers: 1,
  outputDir: "./test-results/playwright",
  use: {
    baseURL: "http://127.0.0.1:4173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: {
    command: "pnpm --filter @research-frontier-atlas/web start",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
