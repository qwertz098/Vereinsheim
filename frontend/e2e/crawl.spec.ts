import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "@playwright/test";
test("crawl", async ({ page }) => {
  test.setTimeout(300_000);
  const data = mkdtempSync(join(tmpdir(), "vh-crawl-"));
  const frontend = resolve(import.meta.dirname, "..");
  const server = spawn("uv", ["run", "--frozen", "python", "-m", "app.desktop", "--data", join(data, "club"), "--web", join(frontend, "dist")], { cwd: resolve(frontend, "..", "backend"), stdio: ["pipe", "pipe", "ignore"] });
  const url = await new Promise<string>((ok) => { let s = ""; server.stdout!.on("data", (c: Buffer) => { s += c; const l = s.split("\n").find((x) => x.includes('"state"')); if (l) ok(JSON.parse(l).url); }); });
  await page.addInitScript(() => localStorage.setItem("vh-locale", "de"));
  await page.goto(url);
  await page.waitForTimeout(1500);
  const api = (method: string, path: string, body?: unknown) => page.evaluate(async ([m, p, b]) => {
    const r = await fetch(`/api/v1${p}`, { method: m as string, headers: { "content-type": "application/json", "x-vereinsheim": "1", "x-requested-with": "vereinsheim" }, body: b ? JSON.stringify(b) : undefined });
    const t = await r.text(); if (!r.ok) console.log(p, r.status, t); return t ? JSON.parse(t) : null; }, [method, path, body] as const);
  page.on("console", (m) => console.log("C", m.text().slice(0, 200)));
  const mods = await api("GET", "/public/club/modules");
  await api("PATCH", "/club/modules", Object.fromEntries(Object.keys(mods).map((k) => [k, true])));
  const d = await api("POST", "/departments", { name: "Turnen" });
  const g = await api("POST", "/groups", { name: "Kinder", department_id: d.id });
  const ms: number[] = [];
  for (const [n, role] of ["coach", "coach", "participant"].entries()) {
    ms.push((await api("POST", "/members", { first_name: `V${n}`, last_name: "Kern", birth_date: n === 2 ? "2015-02-02" : "1980-02-02", joined_on: "2020-01-01", email: `v${n}@example.org`, groups: [{ group_id: g.id, role, since: "2020-01-01" }] })).id);
  }
  const s = await api("POST", "/attendance/session", { group_id: g.id, day: new Date().toISOString().slice(0, 10), start_time: "10:00", end_time: "11:00" });
  const runs = [await api("POST", "/guides", { kind: "setup" }), await api("POST", "/guides", { kind: "coach_new", joining: [ms[0]] }),
    await api("POST", "/guides", { kind: "coach_change", leaving: [ms[0]], joining: [ms[1]] }), await api("POST", "/guides", { kind: "board_change", leaving: [ms[0]], joining: [ms[1]] })];
  const out: string[] = [];
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto(new URL("/admin/members", url).href);
  await page.locator("button.opener").click();
  await page.waitForTimeout(800);
  const links = (sel: string) => page.locator(sel).evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? "").filter((h) => h.startsWith("/admin")));
  const pages = new Set([...(await links("#admin-menu a")), "/admin/settings", `/admin/members/${ms[0]}`, ...runs.filter(Boolean).map((r) => `/admin/guides/${r.id}`)]);
  await page.setViewportSize({ width: 1280, height: 900 });
  const done = new Set<string>();
  for (const p of pages) {
    if (done.has(p)) continue; done.add(p);
    await page.goto(new URL(p, url).href);
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => document.querySelectorAll("details").forEach((x) => (x.open = true)));
    await page.waitForTimeout(150);
    for (const t of [...(await links(".tabs a")), ...(await links("main nav a, main ol a"))]) pages.add(t);
    out.push(`\n##### ${p}\n${await page.locator("main").innerText()}`);
    if (p.includes("/guides/")) {
      const n = await page.locator("main ol li button, main nav button").count();
      for (let i = 0; i < n; i++) {
        await page.locator("main ol li button, main nav button").nth(i).click().catch(() => null);
        await page.waitForTimeout(500);
        out.push(`\n##### ${p} step ${i}\n${await page.locator("main").innerText()}`);
      }
    }
  }
  console.log(done.size, JSON.stringify(s).slice(0, 80));
  writeFileSync("/tmp/crawl.txt", out.join("\n"));
  server.stdin!.end();
});
