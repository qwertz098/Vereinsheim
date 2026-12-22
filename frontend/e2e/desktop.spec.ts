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

// Kristian, 2026-12-22: „Der ganze online Kram ist ja eher nix für die Desktop App“. Every page, tab and step of the
// procedures is read; a word of a server on it fails, unless the page means something outside the app.
const ONLINE = /portal|\blinks?\b|-link|homepage|website|\bserver|internet|mitgliederbereich|browser|verwaltungsnutzer|\bkonten und rollen|api-token|impressum|auf dem handy/i;
const MEANT: [RegExp, RegExp][] = [ // page, text
  [/settings\/modules|step=modules/, /^Nicht in dieser App: /],
  [/letterhead/, /^links$/], // left
  [/settings\/local/, /Ins Internet geht nichts/],
  [/settings\/privacy/, /Internet und von anderen Rechnern ist sie nicht erreichbar|auf eure Website|im Aushang oder auf der Website|Aufsichtsbehörde/],
  [/settings\/setup|guides\/1(\?step=file)?$/, /Website/], // the club's own website is a source for the set-up file
  [/consents/, /auf der (Vereinsw|W)ebsite/], // consents for a website the club has elsewhere
  [/messages\/settings|step=messages/, /SMTP-Server|je Empfänger einen Link vor/],
  [/qualifications\/settings/, /Mailserver einrichten/],
  [/step=others/, /Internet-Domain/],
];

test("no page speaks of what only a server has", async ({ page }) => {
  test.setTimeout(300_000);
  await close();
  rmSync(join(data, "club"), { recursive: true, force: true });
  await page.addInitScript(() => localStorage.setItem("vh-locale", "de"));
  await page.setViewportSize(PHONE);
  await page.goto(await open());
  await expect(page).toHaveURL(/\/admin\/guides$/); // an empty club starts with the procedures
  const api = <T>(method: string, path: string, body?: unknown): Promise<T> => page.evaluate(async ([m, p, b]) => {
    const r = await fetch(`/api/v1${p}`, { method: m, headers: { "Content-Type": "application/json", "X-Vereinsheim": "1" }, body: b });
    if (!r.ok) throw new Error(`${p}: ${await r.text()}`);
    return r.json();
  }, [method, path, body ? JSON.stringify(body) : undefined] as const) as Promise<T>;
  const modules = await api<Record<string, boolean>>("GET", "/public/club/modules");
  await api("PATCH", "/club/modules", Object.fromEntries(Object.keys(modules).map((k) => [k, true])));
  const department = await api<{ id: number }>("POST", "/departments", { name: "Turnen" });
  const group = await api<{ id: number }>("POST", "/groups", { name: "Kinder", department_id: department.id });
  const ids: number[] = [];
  for (const [n, role] of ["coach", "coach", "participant"].entries()) {
    ids.push((await api<{ id: number }>("POST", "/members", { first_name: `V${n}`, last_name: "Kern", birth_date: n === 2 ? "2015-02-02" : "1980-02-02",
      joined_on: "2020-01-01", email: `v${n}@example.org`, groups: [{ group_id: group.id, role, since: "2020-01-01" }] })).id);
  }
  const sides = { leaving: [ids[0]], joining: [ids[1]] };
  const pages = new Set(["/admin/settings", `/admin/members/${ids[0]}`]);
  for (const body of [{ kind: "setup" }, { kind: "coach_new", joining: [ids[1]] }, { kind: "coach_change", ...sides }, { kind: "board_change", ...sides }]) {
    pages.add(`/admin/guides/${(await api<{ id: number }>("POST", "/guides", body)).id}`);
  }
  const links = (selector: string) => page.locator(selector).evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? "").filter((h) => h.startsWith("/admin")));
  await page.goto(new URL("/admin/members", page.url()).href);
  await page.locator("button.opener").click();
  await expect(page.locator("#admin-menu a").first()).toBeVisible();
  for (const path of await links("#admin-menu a")) pages.add(path);
  await page.setViewportSize({ width: 1280, height: 900 });
  const found: string[] = [];
  for (const path of pages) { // tabs and steps are added while it runs
    await page.goto(new URL(path, page.url()).href);
    await expect(page.locator("main h1").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    for (const more of [...(await links(".tabs a")), ...(await links("main nav a"))]) pages.add(more);
    for (const line of (await page.locator("main").innerText()).split("\n")) {
      if (ONLINE.test(line) && !MEANT.some(([where, what]) => where.test(path) && what.test(line))) found.push(`${path}: ${line.slice(0, 160)}`);
    }
  }
  expect(pages.size).toBeGreaterThan(110);
  expect([...new Set(found)]).toEqual([]);
});
