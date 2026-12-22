// The layout of every administration page and all its tabs, at phone, tablet and desktop size (1100 px: the narrowest with the whole menu): nothing is wider than
// the window, no text or control lies over another, the open tab is in sight, icons stand on whole pixels. The pages
// come from the menu, so a new page or tab is covered by itself.
import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const SIZES = [{ width: 360, height: 780 }, { width: 768, height: 1024 }, { width: 1100, height: 800 }, { width: 1280, height: 900 }];

/** What is wrong with the layout of the page as it stands, in words. */
function faults(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    interface Box { l: number; t: number; r: number; b: number }
    const out = new Set<string>();
    const width = document.documentElement.clientWidth;
    if (document.documentElement.scrollWidth > width) out.add(`${document.documentElement.scrollWidth}px wide in a ${width}px window`);

    // floating on purpose (the save bar over the form, the first column over the scrolled ones): not looked at
    const floats = (e: Element | null): boolean => e !== null && (["sticky", "fixed"].includes(getComputedStyle(e).position) || floats(e.parentElement));
    // kept for screen readers only (clipped to nothing)
    const clipped = (e: Element | null): boolean => e !== null && (getComputedStyle(e).clip !== "auto" || clipped(e.parentElement));
    const shown = (e: Element) => e.checkVisibility({ visibilityProperty: true, contentVisibilityAuto: true }) && !floats(e) && !clipped(e);
    // what is left of a box after the scrolling and cutting elements around it
    // oxlint-disable-next-line unicorn/consistent-function-scoping -- runs in the page
    const cut = (r: DOMRect, from: Element | null): Box => {
      const box = { l: r.left, t: r.top, r: r.right, b: r.bottom };
      for (let p = from; p && p !== document.body; p = p.parentElement) {
        if (getComputedStyle(p).overflow === "visible") continue;
        const q = p.getBoundingClientRect();
        box.l = Math.max(box.l, q.left);
        box.t = Math.max(box.t, q.top);
        box.r = Math.min(box.r, q.right);
        box.b = Math.min(box.b, q.bottom);
      }
      return box;
    };
    const items: { e: Element; box: Box; text: string }[] = [];
    for (const e of document.querySelectorAll("button, a, input, select, textarea")) {
      if (!shown(e)) continue;
      const inline = getComputedStyle(e).display === "inline";
      for (const r of inline ? e.getClientRects() : [e.getBoundingClientRect()]) {
        items.push({ e, box: cut(r, e.parentElement), text: `<${e.localName}> ${(e.textContent || e.getAttribute("aria-label") || "").trim().slice(0, 40)}` });
      }
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const e = n.parentElement;
      const text = n.textContent?.trim();
      if (!e || !text || e.closest("button, a, select, textarea, svg, script, style") || !shown(e)) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) items.push({ e, box: cut(r, e), text: text.slice(0, 40) });
    }
    items.forEach((a, i) => {
      for (const b of items.slice(i + 1)) {
        if (a.e.contains(b.e) || b.e.contains(a.e)) continue;
        const w = Math.min(a.box.r, b.box.r) - Math.max(a.box.l, b.box.l);
        const h = Math.min(a.box.b, b.box.b) - Math.max(a.box.t, b.box.t);
        if (w > 3 && h > 4) out.add(`"${a.text}" and "${b.text}" lie over each other`);
      }
    });

    const tab = document.querySelector(".tabs a.active")?.getBoundingClientRect();
    if (tab && (tab.left < 0 || tab.right > width)) out.add("the open tab is out of sight");
    // oxlint-disable-next-line unicorn/consistent-function-scoping -- runs in the page
    const off = (v: number) => Math.abs(v - Math.round(v)) > 0.02;
    for (const e of document.querySelectorAll("svg.wb-ico")) {
      if (!e.checkVisibility()) continue;
      const r = e.getBoundingClientRect();
      if (off(r.left) || off(r.top + window.scrollY)) out.add(`the icon of "${e.closest("button, a")?.textContent?.trim()}" stands at ${r.left}, ${r.top}`);
    }
    return [...out];
  });
}

test("every page and tab: nothing too wide, nothing over another, the open tab in sight, icons sharp", async ({ admin, api }) => {
  test.setTimeout(240_000);
  // names without a place to break, in the lists, tables, headings and statistics
  const long = `Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft${Date.now()}`;
  const day = new Date().toISOString().slice(0, 10);
  const before = await api<Record<string, boolean>>("GET", "/public/club/modules");
  await api("PATCH", "/club/modules", Object.fromEntries(Object.keys(before).map((key) => [key, true])));
  try {
    const department = await api<{ id: number }>("POST", "/departments", { name: `Bereich${long}` });
    const group = await api<{ id: number }>("POST", "/groups", { name: `Gruppe${long}`, department_id: department.id });
    const roles = ["coach", "participant"].map((role) => ({ group_id: group.id, role, since: "2020-01-01" }));
    for (const [n, role] of roles.entries()) {
      await api("POST", "/members", { first_name: `Vorname${n}`, last_name: `Name${long}`, city: `Ort${long}`, email: `${long}@example.org`,
        birth_date: "2012-02-02", joined_on: "2020-01-01", groups: [role] });
    }
    await api("POST", "/attendance/session", { group_id: group.id, day, start_time: "10:00", end_time: "11:00" });
    await admin.setViewportSize({ width: 360, height: 780 });
    await admin.goto("/admin/members");
    await admin.locator("button.opener").click();
    const links = (selector: string) => admin.locator(selector).evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? "").filter((h) => h.startsWith("/admin")));
    await expect(admin.locator("#admin-menu a").first()).toBeVisible();
    const pages = new Set(await links("#admin-menu a"));
    expect(pages.size).toBeGreaterThan(15);
    const found: string[] = [];
    const done = new Set<string>();
    for (const path of pages) { // tabs are added while it runs
      if (done.has(path)) continue;
      done.add(path);
      await admin.goto(path);
      await expect(admin.locator("main h1").first()).toBeVisible();
      await admin.waitForLoadState("networkidle");
      for (const tab of await links(".tabs a")) pages.add(tab);
      for (const size of SIZES) {
        await admin.setViewportSize(size);
        // two frames: the layout, then the icons moved onto whole pixels
        await admin.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(ok)))));
        found.push(...(await faults(admin)).map((f) => `${path} at ${size.width}: ${f}`));
      }
    }
    expect(done.size).toBeGreaterThan(60);
    expect(found).toEqual([]);
  } finally {
    await api("PATCH", "/club/modules", before);
  }
});

test("a form opened from a long list comes into sight, one that is always there stays put", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { fees: true });
  const names = Array.from({ length: 12 }, (_, n) => `Layout ${n} ${Date.now()}`);
  const made = await Promise.all(names.map((name) => api<{ id: number }>("POST", "/fees/categories", { name, age_from: null, age_to: null, sort: 900 })));
  try {
    await admin.setViewportSize({ width: 360, height: 780 });
    await admin.goto("/admin/fees/rates");
    const row = admin.locator("li", { hasText: names[0] });
    await expect(row).toBeVisible();
    await admin.waitForLoadState("networkidle");
    expect(await admin.evaluate(() => window.scrollY), "opening the page does not scroll").toBe(0);
    await row.getByRole("button", { name: "Edit" }).click();
    await expect(admin.getByRole("heading", { name: "Change the category" })).toBeInViewport();
  } finally {
    await Promise.all(made.map((c) => api("DELETE", `/fees/categories/${c.id}`)));
  }
});
