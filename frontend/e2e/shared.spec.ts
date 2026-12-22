// Two computers with one club (backend app/shared): two programs with their own data and one folder between them.
import { spawn, type ChildProcess } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { PHONE } from "./fixtures";

const KEY = "a key for both computers";
const place = mkdtempSync(join(tmpdir(), "vh-shared-"));
const folder = join(place, "OneDrive");
mkdirSync(folder);
const running = new Map<string, ChildProcess>();

function open(name: string, port: number): Promise<string> {
  const frontend = resolve(import.meta.dirname, "..");
  const args = ["run", "--frozen", "python", "-m", "app.desktop", "--data", join(place, name), "--web", join(frontend, "dist"), "--shared", folder, "--port", String(port)];
  const server = spawn("uv", args, { cwd: resolve(frontend, "..", "backend"), stdio: ["pipe", "pipe", "ignore"] });
  running.set(name, server);
  return new Promise((done, fail) => {
    let said = "";
    server.stdout!.on("data", (chunk: Buffer) => {
      said += chunk.toString();
      const line = said.split("\n").find((l) => l.includes('"state"'));
      if (line) done((JSON.parse(line) as { url: string }).url);
    });
    server.once("exit", (code) => fail(new Error(`ended (${code}): ${said}`)));
  });
}

async function close(name: string): Promise<void> {
  const server = running.get(name);
  running.delete(name);
  if (!server || server.exitCode !== null) return;
  const ended = new Promise((done) => server.once("exit", done));
  server.stdin!.end();
  await ended;
}

test.afterAll(async () => {
  for (const name of running.keys()) await close(name);
  rmSync(place, { recursive: true, force: true });
});

const shot = (p: Page, name: string): Promise<unknown> => p.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
const settings = (page: Page): Promise<unknown> => page.goto(`${new URL(page.url()).origin}/admin/settings/shared`);
async function add(page: Page, name: string): Promise<number> {
  return page.evaluate(async (first) => {
    const r = await fetch("/api/v1/members", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Vereinsheim": "1" },
      body: JSON.stringify({ first_name: first, last_name: "Kern", joined_on: "2026-01-01" }),
    });
    return r.status;
  }, name);
}

test("one works, the other reads; handing over, taking over, two states", async ({ page, browser }) => {
  test.setTimeout(180_000);
  const other = await (await browser.newContext()).newPage();

  // the first computer shares its club
  await page.goto(await open("first", 8790));
  await expect(page.getByText("A shared folder is chosen but not set up yet.")).toBeVisible();
  expect(await add(page, "Anna")).toBe(200);
  await page.getByRole("link", { name: "Set up", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Share this club" })).toBeVisible();
  await page.getByLabel("Name of this computer").fill("Treasurer");
  await page.getByLabel(/New backup key/).fill(KEY);
  await page.getByLabel("Repeat the key").fill(KEY);
  await shot(page, "start");
  await page.setViewportSize(PHONE);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(PHONE.width);
  await shot(page, "start-phone");
  await page.getByRole("button", { name: "Share", exact: true }).click();
  await expect(page.getByText("This computer works.")).toBeVisible({ timeout: 30_000 });
  await page.setViewportSize({ width: 1280, height: 900 });

  // the second one takes part and only reads
  await other.goto(await open("second", 8791));
  await settings(other);
  await expect(other.getByText(/Treasurer wrote it last/)).toBeVisible();
  await other.getByLabel("Name of this computer").fill("Chair");
  await other.getByLabel("Backup key").fill(KEY);
  await other.getByRole("button", { name: "Take part" }).click();
  await other.getByRole("alertdialog").getByRole("button", { name: "Take part" }).click();
  await expect(other.getByText(/Only reading here: Treasurer has been working since/)).toBeVisible({ timeout: 30_000 });
  await shot(other, "reading");
  expect(await add(other, "Berta")).toBe(409);
  await other.setViewportSize(PHONE);
  await shot(other, "reading-phone");
  await other.setViewportSize({ width: 1280, height: 900 });

  // handed over without closing
  await page.getByRole("button", { name: "Let others work" }).click();
  await expect(page.getByText("Nobody else is working at the moment.")).toBeVisible({ timeout: 30_000 });
  await close("second");
  await other.goto(await open("second", 8791));
  await expect(other.getByRole("heading", { name: "Members" })).toBeVisible();
  await expect(other.getByText("Only reading here")).toHaveCount(0);
  expect(await add(other, "Berta")).toBe(200);

  // both change something: the first took over while the second had not written yet
  await page.getByRole("button", { name: "Work here now" }).click();
  await expect(page.getByText("This computer works.")).toBeVisible({ timeout: 30_000 });
  expect(await add(page, "Carla")).toBe(200);
  await close("first"); // writes its state
  await close("second"); // sees it and writes none
  await other.goto(await open("second", 8791));
  await expect(other.getByText("Two computers worked at the same time")).toBeVisible();
  await shot(other, "conflict");
  await other.setViewportSize(PHONE);
  await expect.poll(() => other.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(PHONE.width);
  await shot(other, "conflict-phone");
  await other.getByRole("button", { name: "Use this one" }).first().click();
  await other.getByRole("button", { name: "Yes, this one counts" }).click();
  await expect(other.getByText("Two computers worked at the same time")).toHaveCount(0, { timeout: 30_000 });
  await other.goto(`${new URL(other.url()).origin}/admin/members`);
  await expect(other.getByText("Berta")).toBeVisible();
  await expect(other.getByText("Carla")).toHaveCount(0);
});
