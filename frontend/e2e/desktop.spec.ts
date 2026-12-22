// The desktop app's web side (backend app/desktop.py): the same process as the window starts, with its own data folder.
import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { PHONE, watch } from "./fixtures";

const PASSWORD = "correct horse battery";
const data = mkdtempSync(join(tmpdir(), "vh-desktop-"));
let server: ChildProcess;

/** Starts the app as the window does and gives the address it opens (with its one-time ticket). */
function open(): Promise<string> {
  const frontend = resolve(import.meta.dirname, "..");
  const args = ["run", "--frozen", "python", "-m", "app.desktop", "--data", join(data, "club"), "--web", join(frontend, "dist")];
  server = spawn("uv", args, { cwd: resolve(frontend, "..", "backend"), stdio: ["pipe", "pipe", "ignore"] });
  return new Promise((done, fail) => {
    let said = "";
    server.stdout!.on("data", (chunk: Buffer) => {
      said += chunk.toString();
      const line = said.split("\n").find((l) => l.includes('"state"'));
      if (!line) return;
      const got = JSON.parse(line) as { state: string; url?: string };
      if (got.url) done(got.url);
      else fail(new Error(line));
    });
    server.once("exit", (code) => fail(new Error(`ended (${code}): ${said}`)));
  });
}

async function close(): Promise<void> {
  if (server.exitCode !== null) return;
  const ended = new Promise((done) => server.once("exit", done));
  server.stdin!.end();
  await ended;
}

test.afterAll(async () => {
  await close();
  rmSync(data, { recursive: true, force: true });
});

test("opens without signing in, hides what needs a server, asks once a password is set", async ({ page, browser }) => {
  const problems: string[] = [];
  await watch(page, problems);
  await page.goto(await open());
  await expect(page).toHaveURL(/\/admin/);
  await expect(page.getByRole("button", { name: /sign out/i })).toHaveCount(0);

  const origin = new URL(page.url()).origin;
  const stranger = await browser.newContext();
  const other = await stranger.newPage();
  await other.goto(`${origin}/admin`);
  await expect(other.getByText("Close Vereinsheim and open it again.")).toBeVisible();
  await stranger.close();
  await page.goto(`${origin}/admin/settings/backup`);
  await expect(page.getByText("Back up every day the program runs, and when it closes")).toBeVisible();
  await expect(page.getByText("Git repository")).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("backup.png"), fullPage: true });
  await page.goto(`${origin}/admin/settings/local`);
  await expect(page.getByRole("heading", { name: "Where the data is" })).toBeVisible();
  await expect(page.getByText(join(data, "club"), { exact: true })).toBeVisible();
  for (const name of ["Accounts", "API access"]) await expect(page.getByRole("link", { name, exact: true })).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath("settings.png"), fullPage: true });
  await page.setViewportSize(PHONE);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(PHONE.width); // the menu folds after the resize
  await page.screenshot({ path: test.info().outputPath("settings-phone.png"), fullPage: true });

  await page.getByLabel("New password").fill(PASSWORD);
  await page.getByLabel("Repeat").fill(PASSWORD);
  await page.getByRole("button", { name: "Switch password on" }).click();
  await expect(page.getByText("The app asks for the password when it opens.")).toBeVisible();

  // the program's end is the end of its sessions; without a password no other browser gets in at all
  await close();
  expect(existsSync(join(data, "club", "password.json"))).toBe(true);
  await page.goto(await open());
  await expect(page.getByLabel("Password")).toBeVisible();
  await expect(page.getByLabel("Username")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Forgotten the password?" })).toHaveAttribute("href", "/help/ops/desktop/#password");
  await page.screenshot({ path: test.info().outputPath("login-phone.png"), fullPage: true });
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();
  expect(problems).toEqual([]);
});
