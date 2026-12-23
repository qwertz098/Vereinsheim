// The administration's menu with many and with few modules, the first page of accounts with one role, the page of a
// switched-off module, the coach's sections on a phone, and which texts a visitor loads.
import type { Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";
import { ADMIN } from "./global-setup";

type Modules = Record<string, boolean>;
type Api = <T = Record<string, unknown>>(m: string, p: string, d?: unknown) => Promise<T>;

/** Runs `work` with only the modules `on` chooses, then puts back what was on before. */
async function withModules(api: Api, on: (key: string) => boolean, work: () => Promise<void>): Promise<void> {
  const before = await api<Modules>("GET", "/public/club/modules");
  try {
    await api("PATCH", "/club/modules", Object.fromEntries(Object.keys(before).map((m) => [m, on(m)])));
    await work();
  } finally {
    await api("PATCH", "/club/modules", before);
  }
}

const GROUPS = {
  Members: ["Members", "Families", "Structure", "Sign-ups", "Consents", "Members' area"],
  Money: ["Fees", "Petty cash", "Coach payments", "Donations"],
  Sport: ["Attendance", "Training plan", "Competitions", "Sports Badge", "Halls", "Qualifications"],
  Club: ["Assemblies", "Work hours", "Honours", "Reports", "Procedures"],
  Communication: ["Messages", "Mail", "Website"],
};
const headerHeight = async (page: Page) => (await page.locator("header.top").boundingBox())!.height;

test("the menu with every module on a phone: one button, every page in it", async ({ admin, api }) => {
  // a long name in the list below must not push the page wide
  await api("POST", "/members", { first_name: "Ada", last_name: "Wolfeschlegelsteinhausenbergerdorfvoralternwarengewissenhaft", joined_on: "2020-01-01" });
  await withModules(api, () => true, async () => {
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/members");
    const button = admin.getByRole("button", { name: "Menu: Members" }); // says where you are
    await expect(button).toHaveAttribute("aria-expanded", "false");
    expect(await headerHeight(admin)).toBeLessThanOrEqual(70);
    const menu = admin.getByRole("navigation", { name: "Menu" });
    await expect(menu).toBeHidden();
    await button.click();
    await expect(button).toHaveAttribute("aria-expanded", "true");
    for (const [group, pages] of Object.entries(GROUPS)) {
      const list = menu.getByRole("list", { name: group, exact: true });
      await expect(list.getByRole("link")).toHaveCount(pages.length);
      for (const name of pages) await expect(list.getByRole("link", { name, exact: true })).toBeVisible();
    }
    await expect(menu.getByRole("link", { name: "Members", exact: true })).toHaveAttribute("aria-current", "page");
    await expect(admin.getByRole("button", { name: "Sign out" })).toBeVisible();
    await expectNoOverflow(admin, "the open menu");
    // Escape closes it and the focus is on the button again
    await menu.getByRole("link", { name: "Fees" }).focus();
    await admin.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(button).toBeFocused();
    // following a link closes it, the button names the new page
    await button.click();
    await menu.getByRole("link", { name: "Honours" }).click();
    await expect(admin).toHaveURL(/\/admin\/honours$/);
    await expect(admin.getByRole("button", { name: "Menu: Honours" })).toHaveAttribute("aria-expanded", "false");
    await expect(menu).toBeHidden();
  });
});

for (const width of [1100, DESKTOP.width]) {
  test(`the menu with every module at ${width} px: one row, groups by keyboard and mouse`, async ({ admin, api }) => {
    await withModules(api, () => true, async () => {
      await admin.setViewportSize({ width, height: 800 });
      for (const language of ["de", "en"]) {
        await api("PATCH", "/me", { language });
        await admin.goto("/admin/members");
        await admin.evaluate((l) => localStorage.setItem("vh-locale", l), language);
        await admin.reload();
        await expect(admin.locator("main h1").first()).toHaveText(language === "de" ? "Mitglieder" : "Members");
        expect(await headerHeight(admin), language).toBeLessThanOrEqual(70);
        await expectNoOverflow(admin, `the menu in ${language}`);
      }
      const menu = admin.getByRole("navigation", { name: "Menu" });
      const group = (name: string) => menu.getByRole("button", { name, exact: true });
      for (const [name, pages] of Object.entries(GROUPS)) {
        await expect(menu.getByRole("link", { name: pages.at(-1), exact: true })).toBeHidden();
        await group(name).click(); // opening one closes the one before
        await expect(menu.locator('[aria-expanded="true"]')).toHaveCount(1);
        for (const page of pages) await expect(menu.getByRole("link", { name: page, exact: true })).toBeInViewport({ ratio: 1 });
      }
      await admin.locator("main h1").first().click(); // a click beside it closes it
      await expect(menu.locator('[aria-expanded="true"]')).toHaveCount(0);
      // by keyboard
      await group("Money").focus();
      await admin.keyboard.press("Enter");
      await expect(group("Money")).toHaveAttribute("aria-expanded", "true");
      await admin.keyboard.press("Tab");
      await expect(menu.getByRole("link", { name: "Fees" })).toBeFocused();
      await admin.keyboard.press("Escape");
      await expect(group("Money")).toHaveAttribute("aria-expanded", "false");
      await expect(group("Money")).toBeFocused();
      await admin.keyboard.press("Enter");
      for (let i = 0; i < GROUPS.Money.length + 1; i++) await admin.keyboard.press("Tab");
      await expect(group("Sport")).toBeFocused(); // past its end: closed
      await expect(group("Money")).toHaveAttribute("aria-expanded", "false");
      await group("Money").click();
      await menu.getByRole("link", { name: "Donations" }).click();
      await expect(admin).toHaveURL(/\/admin\/donations$/);
      await expect(group("Money")).toHaveAttribute("aria-expanded", "false");
    });
  });
}

test("the menu of a small club: every page plainly, no groups", async ({ admin, api }) => {
  await withModules(api, (m) => m === "fees", async () => {
    await admin.setViewportSize(DESKTOP);
    await admin.goto("/admin/members");
    const menu = admin.getByRole("navigation", { name: "Menu" });
    await expect(menu.getByRole("link")).toHaveText(["Members", "Families", "Structure", "Consents", "Fees", "Procedures", ""]);
    await expect(menu.getByRole("link").last()).toHaveAttribute("aria-label", "Settings");
    await expect(menu.getByRole("button")).toHaveCount(0);
  });
});

test("accounts with one role start on a page they can use; a switched-off module is named as in the settings", async ({ admin, api, browser }) => {
  void admin;
  const start = async (role: string, address: RegExp, check?: (page: Page) => Promise<void>) => {
    const login = `${role}-${Date.now()}`;
    await api("POST", "/admin-users", { login, password: ADMIN.password, roles: [role] });
    const page = await browser.newPage({ viewport: DESKTOP });
    const problems: string[] = [];
    await watch(page, problems);
    await page.goto("/admin/login");
    await page.getByLabel("Username").fill(login);
    await page.getByLabel("Password").fill(ADMIN.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(address);
    await check?.(page);
    expect(problems).toEqual([]);
    await page.close();
  };
  await withModules(api, (m) => m === "homepage", async () => {
    await start("homepage", /\/admin\/homepage$/);
    await start("pettycash", /\/admin\/settings\/account$/, async (page) => {
      await page.goto("/admin/pettycash");
      await expect(page.getByRole("alert").first()).toHaveText("The module “Petty cash” is switched off (Settings › Modules).");
    });
  });
});

test("the coach's page with every module on a phone: every section in sight, sessions from the left", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "U10 Reiter" });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Rita", last_name: "Reiter",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/attendance/schedules", { group_id: group.id, weekday: (new Date().getUTCDay() + 6) % 7,
    start_time: "17:00", end_time: "18:30", place: "Halle", valid_from: "2026-01-01" });
  await withModules(api, () => true, async () => {
    const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
    const phone = await browser.newPage({ viewport: PHONE });
    await phone.goto(link.path);
    const tabs = phone.getByRole("navigation", { name: "Parts" }).getByRole("button");
    await expect(tabs.first()).toBeVisible();
    expect(await tabs.count()).toBeGreaterThanOrEqual(9);
    for (const tab of await tabs.all()) await expect(tab).toBeInViewport({ ratio: 1 });
    const session = phone.locator("button.row.open").first();
    const [box, name] = [await session.boundingBox(), await session.locator("strong").boundingBox()];
    expect(name!.x - box!.x, "the group's name starts at the left").toBeLessThan(20);
    await phone.close();
  });
});

test("a visitor loads the texts of one language, and another one when chosen", async ({ browser }) => {
  for (const [locale, own, other] of [["de-DE", "de", "en"], ["en-GB", "en", "de"]] as const) {
    const page = await browser.newPage({ locale });
    const files: string[] = [];
    page.on("request", (r) => files.push(new URL(r.url()).pathname));
    const loaded = (l: string) => files.some((f) => f.startsWith(`/assets/${l}-`) && !f.startsWith("/assets/de-du-"));
    await page.goto("/admin/login");
    await expect(page.getByLabel(own === "de" ? "Benutzername" : "Username")).toBeVisible();
    expect([loaded(own), loaded(other)]).toEqual([true, false]);
    await page.locator(".lang select").selectOption(other);
    await expect(page.getByLabel(other === "de" ? "Benutzername" : "Username")).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("lang", other);
    await page.close();
  }
});
