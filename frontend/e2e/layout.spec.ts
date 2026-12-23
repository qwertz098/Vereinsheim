// The layout of every administration page and all its tabs, at phone, tablet and desktop size (1100 px: the narrowest
// with the whole menu): nothing is wider than the window, no text or control lies over another, the open tab is in
// sight, icons stand on whole pixels. The pages come from the menu, so a new page or tab is covered by itself.
import { faultsAtSizes } from "./faults";
import { expect, test } from "./fixtures";
import { ADMIN } from "./global-setup";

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
    // the login of an account has at most 64 characters
    await api("POST", "/admin-users", { login: long.slice(-60).toLowerCase(), name: `Name ${long}`, email: `${long}@example.org`, password: ADMIN.password, roles: ["treasurer", "members", "messages"] });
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
      found.push(...(await faultsAtSizes(admin, path)));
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
    await expect(admin.getByRole("heading", { name: "Edit the category" })).toBeInViewport();
  } finally {
    await Promise.all(made.map((c) => api("DELETE", `/fees/categories/${c.id}`)));
  }
});
