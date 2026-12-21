import { existsSync } from "node:fs";

import { defineConfig, devices } from "@playwright/test";

// Browser end-to-end tests (part of ./ci.sh; alone: ./ci.sh e2e). They use the Chrome installed on the machine, no
// browser download: E2E_CHROME names a browser, else /usr/bin/google-chrome (Linux, GitHub's runners), else
// Playwright's "chrome" channel finds the installed Google Chrome (Windows, macOS). e2e/global-setup.ts starts the
// server with the built web app (npm run build first) on a free port with a throwaway data folder.
const executablePath = process.env.E2E_CHROME ?? (existsSync("/usr/bin/google-chrome") ? "/usr/bin/google-chrome" : "");
const browser = executablePath ? { launchOptions: { executablePath, args: ["--no-sandbox"] } } : { channel: "chrome" };

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1, // one server, one database: tests set up their own data but share the club
  retries: 0,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  timeout: 30_000,
  use: {
    ...devices["Desktop Chrome"],
    ...browser,
    trace: "retain-on-failure",
  },
});
