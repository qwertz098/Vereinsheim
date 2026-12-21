import { defineConfig, devices } from "@playwright/test";

// Browser end-to-end tests (./ci.sh e2e). They use the Chrome installed on the machine (no browser download):
// E2E_CHROME names it, default /usr/bin/google-chrome. e2e/global-setup.ts starts the server with the built web app
// (npm run build first) on a free port with a throwaway data folder.
const executablePath = process.env.E2E_CHROME ?? "/usr/bin/google-chrome";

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
    launchOptions: { executablePath, args: ["--no-sandbox"] },
    trace: "retain-on-failure",
  },
});
