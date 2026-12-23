// The web app in a real browser against the real server: sign-in, members at phone size and on the desktop, a fee
// run, the public sign-up with a drawn signature, a cancellation link, the language switch, and on every page: no
// sideways scrolling at 390 px, no console error, no CSP violation (fixtures.ts).
import { readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

import { ADMIN } from "./global-setup";
import { DESKTOP, expect, expectNoOverflow, PHONE, sign, test, watch } from "./fixtures";

/** The fixture `api`: calls the API like the web app does. */
type Api = <T = Record<string, unknown>>(m: string, p: string, d?: unknown) => Promise<T>;

/** A day relative to today, as ISO date (mandates older than 36 months lapse, future ones are refused). */
function daysAgo(days: number): string {
  return new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);
}

const CREDITOR = { creditor_name: "TSV Beispiel 1890 e.V.", creditor_iban: "DE02120300000000202051",
  creditor_id: "DE98ZZZ09999999999" };

test("sign in, switch the language, sign out", async ({ admin, browser, api }) => {
  void admin; // signed in to make the account
  // an account of its own: the wrong password below counts against this login only (5 tries lock a login)
  const login = `e2e-${Date.now()}`;
  await api("POST", "/admin-users", { login, password: ADMIN.password, roles: ["board"] });
  const page = await browser.newPage();
  const problems: string[] = [];
  await watch(page, problems);
  await page.goto("/admin/login");
  await page.getByLabel("Language").selectOption("de");
  await expect(page.getByRole("button", { name: "Anmelden" })).toBeVisible();
  await page.getByLabel("Benutzername").fill(login);
  await page.getByLabel("Passwort").fill("wrong password!");
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByText("Benutzername oder Passwort falsch.")).toBeVisible();
  await page.getByLabel("Passwort").fill(ADMIN.password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(/\/admin\/members$/);
  await page.getByRole("navigation", { name: "Menü" }).getByRole("button", { name: "Mitglieder" }).click();
  await expect(page.getByRole("link", { name: "Mitglieder" }).first()).toBeVisible();
  await page.getByLabel("Language").or(page.getByLabel("Sprache")).first().selectOption("en");
  await expect(page.getByRole("heading", { name: "Members", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/admin\/login/);
  expect(problems).toEqual([]);
  await page.close();
});

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`create and change a member (${label})`, async ({ admin, api }) => {
    await admin.setViewportSize(size);
    await admin.goto("/admin/members/new");
    await admin.getByLabel("First name").fill(`Zoë ${label}`);
    await admin.getByLabel("Last name").fill("Ğüç");
    await admin.getByLabel("Date of birth").fill("2016-02-29");
    await admin.getByLabel("IBAN").fill("DE89 3704 0044 0532 0130 00");
    await admin.getByLabel("Account holder").fill("Eva Ğüç");
    await expectNoOverflow(admin, "the new member form");
    // a slow server: reading a member takes a moment, so anything that reloads the form after creating would land
    // on top of what is typed meanwhile
    await admin.route(/\/api\/v1\/members\/\d+$/, async (route) => {
      if (route.request().method() === "GET") await new Promise((done) => setTimeout(done, 500));
      await route.continue();
    });
    const created = admin.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/v1/members"));
    await admin.getByRole("button", { name: "Save" }).click();
    const id = ((await (await created).json()) as { id: number }).id;
    await expect(admin).toHaveURL(new RegExp(`/admin/members/${id}$`));
    await expect(admin.getByLabel("First name", { exact: true })).toHaveValue(`Zoë ${label}`);
    await expect(admin.getByLabel("IBAN")).toHaveValue(""); // never shown again, only masked
    // typed right after creating: the form of the new member keeps it (no reload over the input)
    await admin.getByLabel("Place").fill("Öhringen");
    await admin.waitForTimeout(800); // longer than the slow read: a reload would have landed by now
    await expect(admin.getByLabel("Place")).toHaveValue("Öhringen");
    const patched = admin.waitForResponse((r) => r.request().method() === "PATCH" && r.url().endsWith(`/api/v1/members/${id}`));
    await admin.getByRole("button", { name: "Save" }).click();
    expect((await patched).status()).toBe(200);
    const stored = await api<{ city: string; has_iban: boolean }>("GET", `/members/${id}`);
    expect(stored.city).toBe("Öhringen");
    expect(stored.has_iban).toBe(true);
    await admin.goto("/admin/members");
    await admin.getByRole("searchbox", { name: "Search" }).fill(`zoe ${label}`);
    await expect(admin.getByText("Ğüç").first()).toBeVisible();
    await expectNoOverflow(admin, "the member list");
  });
}

test("make a draft fee run", async ({ admin, api }) => {
  await api("PATCH", "/fees/settings", CREDITOR);
  // the same server for every test (and every repeat): set up what is missing, take back an earlier draft
  const rates = await api<{ items: unknown[] }>("GET", "/fees/rates");
  if (!rates.items.length) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  const earlier = await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/fees/runs");
  for (const run of earlier.items.filter((r) => r.status === "draft" && r.period_start === "2026-01-01")) {
    await api("DELETE", `/fees/runs/${run.id}`);
  }
  await api("POST", "/members", { first_name: "Jo", last_name: "Zahler", joined_on: "2020-01-01",
    iban: "DE89370400440532013000", account_holder: "Jo Zahler", mandate_signed_on: daysAgo(30) });
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/fees/runs");
  await admin.getByLabel("A day in the period").fill("2026-01-01");
  await admin.getByRole("button", { name: "Make draft" }).click();
  await expect(admin.getByText("Jo Zahler").first()).toBeVisible();
  await expect(admin.getByText(/60[.,]00/).first()).toBeVisible();
  await expectNoOverflow(admin, "the fee run");
  const runs = await api<{ items: { status: string }[] }>("GET", "/fees/runs");
  expect(runs.items.map((r) => r.status)).toContain("draft");
});

test("a draft proposes capping a family fee higher than the members' fees alone (phone)", async ({ admin, api }) => {
  // decisions 2026-12-21 ("Familienbeitrag zur deckelung vorschlagen"); a department of its own keeps the family rate
  // away from the other tests' members
  await api("PATCH", "/fees/settings", { ...CREDITOR, family_cap: false });
  const deps = await api<{ items: { id: number; name: string }[] }>("GET", "/departments");
  const dep = deps.items.find((d) => d.name === "Familienkurs") ?? (await api<{ id: number }>("POST", "/departments", { name: "Familienkurs" }));
  const rates = await api<{ items: { department_id: number | null; kind: string }[] }>("GET", "/fees/rates");
  if (!rates.items.some((r) => r.department_id === dep.id)) {
    await api("POST", "/fees/rates", { department_id: dep.id, amount_cents: 3000, valid_from: "2020-01-01" });
    await api("POST", "/fees/rates", { kind: "family", department_id: dep.id, amount_cents: 12000, valid_from: "2020-01-01" });
  }
  const drafts = async () => {
    const all = await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/fees/runs");
    for (const run of all.items.filter((r) => r.status === "draft" && r.period_start === "2025-07-01")) {
      await api("DELETE", `/fees/runs/${run.id}`);
    }
  };
  await drafts();
  const course = [{ department_id: dep.id, joined_on: "2020-01-01" }];
  // a long name without spaces must not push the page sideways at 390 px
  const long = "Deckelhausen-Hohenzollern-Sigmaringen-Wittelsbach";
  const pa = await api<{ id: number }>("POST", "/members", { first_name: "Pia", last_name: long, joined_on: "2020-01-01",
    iban: "DE89370400440532013000", account_holder: `Pia ${long}`, mandate_signed_on: daysAgo(30), departments: course });
  const kid = await api<{ id: number }>("POST", "/members", { first_name: "Tom", last_name: long, joined_on: "2020-01-01", departments: course });
  await api("POST", "/families", { name: long, member_ids: [pa.id, kid.id], payer_member_id: pa.id });
  try {
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/fees/runs");
    await admin.getByLabel("A day in the period").fill("2025-07-01");
    await admin.getByRole("button", { name: "Make draft" }).click();
    const banner = admin.locator("[data-test=family-cap]");
    await expect(banner).toContainText("more with the family fee than");
    await expect(admin.getByText(/Family fee €120\.00 > individual €60\.00/).first()).toBeVisible();
    await expectNoOverflow(admin, "the draft with the family hint (phone)");
    await banner.getByRole("button", { name: "Cap family fees at the individual sum" }).click();
    await expect(banner).toContainText("every fee run from now on");
    await expectNoOverflow(admin, "the family cap confirmation (phone)");
    await banner.getByRole("button", { name: "Turn on and compute again" }).click();
    await expect(admin.getByText(/capped at the individual fees \(family fee €120\.00\)/).first()).toBeVisible();
    const settings = await api<{ family_cap: boolean }>("GET", "/fees/settings");
    expect(settings.family_cap).toBe(true);
    // the cap switched off elsewhere: the draft says it is stale and computes again
    await api("PATCH", "/fees/settings", { family_cap: false });
    const draft = (await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/fees/runs")).items.find(
      (r) => r.status === "draft" && r.period_start === "2025-07-01",
    )!;
    await admin.goto(`/admin/fees/runs?run=${draft.id}`);
    const stale = admin.locator("[data-test=family-cap-stale]");
    await expect(stale).toContainText("no longer capped");
    await expectNoOverflow(admin, "the stale family cap note (phone)");
    await stale.getByRole("button", { name: "Compute again" }).click();
    await expect(admin.locator("[data-test=family-cap]")).toContainText("more with the family fee than");
    await expect(stale).toHaveCount(0);
    await api("PATCH", "/fees/settings", { family_cap: true });
    await admin.goto("/admin/fees/settings");
    await expect(admin.getByRole("checkbox", { name: "Family fee at most the members' fees alone" })).toBeChecked();
    await expectNoOverflow(admin, "the fee settings with the family cap (phone)");
  } finally {
    await drafts();
    await api("PATCH", "/fees/settings", { family_cap: false });
  }
});

test("a draft fee run in a Swiss club: francs, no SEPA, transfer (phone)", async ({ admin, api }) => {
  // the club changes to francs for this test only: no run is made final, so the currency can go back afterwards
  const drafts = async () => {
    const all = await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/fees/runs");
    for (const run of all.items.filter((r) => r.status === "draft" && r.period_start === "2026-01-01")) {
      await api("DELETE", `/fees/runs/${run.id}`);
    }
  };
  await drafts();
  try {
    await api("PUT", "/club/currency", { currency: "CHF" });
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/fees/settings");
    await expect(admin.getByRole("combobox", { name: "Currency", exact: true })).toHaveValue("CHF");
    await expect(admin.getByRole("checkbox", { name: "Collect fees by SEPA direct debit" })).toBeDisabled();
    await expectNoOverflow(admin, "the fee settings in francs");
    await admin.goto("/admin/fees/runs");
    await admin.getByLabel("A day in the period").fill("2026-01-01");
    await admin.getByRole("button", { name: "Make draft" }).click();
    await expect(admin.getByText(/CHF\s?\d/).first()).toBeVisible();
    await expect(admin.getByText("Pays by transfer: gets a payment request.").first()).toBeVisible();
    await expect(admin.getByLabel("Collection date")).toHaveCount(0);
    await expectNoOverflow(admin, "the fee run in francs");
  } finally {
    await drafts();
    await api("PUT", "/club/currency", { currency: "EUR" });
    await api("PATCH", "/fees/settings", { direct_debit: true });
  }
});

test("sign up through a personal link with a drawn signature (phone)", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/fees/settings", CREDITOR);
  const link = await api<{ path: string }>("POST", "/portal/links", { label: "Mia" });
  const stranger = await browser.newPage({ viewport: PHONE }); // another browser profile: no session
  const problems: string[] = [];
  await watch(stranger, problems);
  await stranger.goto(link.path);
  await stranger.getByLabel("First name").fill("Mia");
  await stranger.getByLabel("Last name").fill("Neu");
  // a reload (or a phone dropping the tab) loses neither the link nor the input (review of step 4)
  await expect.poll(() => stranger.evaluate(() => JSON.stringify(sessionStorage))).toContain("Neu");
  await stranger.reload();
  await expect(stranger.getByLabel("Last name")).toHaveValue("Neu");
  await stranger.getByLabel("Date of birth").fill("1990-05-01");
  await stranger.getByLabel("Street and number").fill("Weg 1");
  await stranger.getByLabel("Postcode").fill("50667");
  await stranger.getByLabel("Place", { exact: true }).fill("Köln");
  await stranger.getByLabel("Phone", { exact: true }).fill("+49 (0)170 123-4567");
  await stranger.getByLabel("Name of the person signing").fill("Mia Neu");
  await expectNoOverflow(stranger, "the sign-up form");
  await sign(stranger);
  await stranger.getByRole("button", { name: "Send sign-up" }).click();
  await expect(stranger.getByText(/thank|received|sent/i).first()).toBeVisible();
  expect(problems).toEqual([]);
  const apps = await api<{ items: { display_name: string }[] }>("GET", "/portal/applications");
  expect(apps.items.map((a) => a.display_name)).toContain("Mia Neu");
  await stranger.close();
});

test("cancel through a personal link", async ({ admin, api, browser }) => {
  void admin;
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Jo", last_name: "Geht",
    joined_on: "2020-01-01" });
  const link = await api<{ path: string }>("POST", `/members/${m.id}/cancel-link`);
  const stranger = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(stranger, problems);
  await stranger.goto(link.path);
  await expect(stranger.getByText(/Hello Jo/)).toBeVisible();
  await stranger.getByLabel("Name of the person signing").fill("Jo Geht");
  await sign(stranger);
  await stranger.getByRole("button", { name: "Cancel membership" }).click();
  // asked in the form, not in a browser dialog (the watch fails the test on any dialog)
  await expect(stranger.getByRole("alert")).toContainText("Cancel the membership as of");
  await stranger.getByRole("button", { name: "Yes, cancel" }).click();
  await expect(stranger.getByRole("heading", { name: "Cancelled" })).toBeVisible();
  const after = await api<{ left_on: string | null; notice_on: string | null }>("GET", `/members/${m.id}`);
  expect(after.left_on).not.toBeNull();
  await stranger.reload();
  await expect(stranger.getByRole("heading", { name: "This link does not work" })).toBeVisible();
  expect(problems).toEqual([]);
  await stranger.close();
});

test("the coach's link on the phone: enter attendance, address book, message, statistics", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "U10 Coach-Test" });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Cora", last_name: "Coach",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const kid = await api<{ id: number }>("POST", "/members", { first_name: "Kai", last_name: "Kicker",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
  void kid;
  const weekday = (new Date().getUTCDay() + 6) % 7; // today's session, Monday = 0 (the server uses the club's day)
  for (const wd of [weekday, (weekday + 6) % 7]) {
    await api("POST", "/attendance/schedules", { group_id: group.id, weekday: wd, start_time: "17:00",
      end_time: "18:30", place: "Halle", valid_from: daysAgo(30) });
  }
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Cora" })).toBeVisible();
  await expect(phone).toHaveURL(/\/coach$/); // the token left the address at once
  await expectNoOverflow(phone, "/coach");
  await phone.locator("button.row.open").first().click();
  await phone.getByRole("button", { name: "Everybody else present" }).click();
  await phone.getByRole("button", { name: "Save" }).click();
  await expect(phone.getByRole("status")).toHaveText("Saved.");
  await expectNoOverflow(phone, "/coach (session)");
  for (const tab of ["Contacts", "Message", "Statistics"]) {
    await phone.getByRole("button", { name: tab, exact: true }).click();
    await phone.waitForLoadState("networkidle");
    await expectNoOverflow(phone, `/coach (${tab})`);
  }
  await expect(phone.getByText("1 sessions led")).toBeVisible();
  // the link stays on the device (an installed app starts at /coach without it)
  await phone.goto("/coach");
  await expect(phone.getByRole("heading", { name: "Hello Cora" })).toBeVisible();
  expect(problems).toEqual([]);
  await phone.close();
});

test("a missing consent in the coach's list: asked in person, ticks stay", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "Consent-Test" });
  const join = (first: string, role: string, more: object = {}) => api<{ id: number }>("POST", "/members", { first_name: first,
    last_name: "Zustimmung", joined_on: "2020-01-01", groups: [{ group_id: group.id, role, since: "2020-01-01" }], ...more });
  const coach = await join("Conny", "coach");
  const kid = await join("Kira", "participant", { birth_date: daysAgo(3000) });
  const text = await api<{ topic: string }>("POST", "/consents/texts", { content: { en: { title: "Team photos", body: "Photos of the team on the website." } } });
  const weekday = (new Date().getUTCDay() + 6) % 7;
  for (const wd of [weekday, (weekday + 6) % 7])
    await api("POST", "/attendance/schedules", { group_id: group.id, weekday: wd, start_time: "17:00", end_time: "18:30", place: "Halle", valid_from: daysAgo(30) });
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.locator("button.row.open").first().click();
  await phone.getByRole("button", { name: "Everybody else present" }).click(); // not saved yet
  const mark = phone.getByRole("button", { name: "Consent missing: Kira Zustimmung" });
  await mark.click();
  const save = phone.getByRole("button", { name: "Save answer" });
  await expect(save).toBeDisabled();
  // other tests publish texts too: answer every one that is open
  for (const yes of await phone.getByRole("radio", { name: "agrees", exact: true }).all()) await yes.check();
  await phone.getByLabel("Parent or guardian who answered (name)").fill("Paula Zustimmung");
  await expectNoOverflow(phone, "/coach (consent)");
  await save.click();
  await expect(mark).toHaveCount(0);
  await expect(phone.getByRole("group", { name: "Kira Zustimmung" }).locator("[aria-pressed=true]")).toHaveAttribute("title", "Present");
  const got = await api<{ items: { topic: string; agreed: boolean; via: string; recorded_by: string }[] }>("GET", `/members/${kid.id}/consents`);
  expect(got.items.find((x) => x.topic === text.topic)).toMatchObject({ agreed: true, via: "coach", recorded_by: "Conny Zustimmung, answered by Paula Zustimmung" });
  await api("POST", `/consents/texts/${text.topic}/retire`, { retired: true }); // the other tests go without it
  expect(problems).toEqual([]);
  await phone.close();
});

test("the coach's link stays on the device: a broken link, a second link, a blocked one, removing it", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "U12 Link-Test" });
  const coach = (first: string) => api<{ id: number }>("POST", "/members", { first_name: first, last_name: "Linktest",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const [a, b] = [await coach("Anna"), await coach("Bert")];
  const linkA = await api<{ path: string }>("POST", "/coaches", { member_id: a.id });
  const linkB = await api<{ id: number; path: string }>("POST", "/coaches", { member_id: b.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  const stored = () => phone.evaluate(() => localStorage.getItem("vh-coach-link"));
  await phone.goto(linkA.path);
  await expect(phone.getByRole("heading", { name: "Hello Anna" })).toBeVisible();
  const tokenA = await stored();
  // a broken link opened later does not touch the stored one
  await phone.goto(`/coach#${"x".repeat(43)}`);
  await expect(phone.getByText("The link you just opened does not work")).toBeVisible();
  expect(await stored()).toBe(tokenA);
  await phone.getByRole("button", { name: "Go on with the saved link" }).click();
  await expect(phone.getByRole("heading", { name: "Hello Anna" })).toBeVisible();
  // another working link, opened in the open tab (only the fragment changes): asked first
  await phone.evaluate((path) => { window.location.hash = path.split("#")[1]!; }, linkB.path);
  await expect(phone.getByRole("heading", { name: "Use the new link?" })).toBeVisible();
  await expectNoOverflow(phone, "/coach (ask)");
  expect(await stored()).toBe(tokenA);
  await phone.getByRole("button", { name: "Go on with the saved link" }).click();
  await expect(phone.getByRole("heading", { name: "Hello Anna" })).toBeVisible();
  await phone.goto(linkB.path);
  await phone.getByRole("button", { name: "Use the new link" }).click();
  await expect(phone.getByRole("heading", { name: "Hello Bert" })).toBeVisible();
  const tokenB = await stored();
  expect(tokenB).not.toBe(tokenA);
  // blocked: not available at the moment, but the link stays on the device
  await api("DELETE", `/coaches/links/${linkB.id}`);
  await phone.goto("/coach");
  await expect(phone.getByRole("heading", { name: "Not available at the moment" })).toBeVisible();
  await expectNoOverflow(phone, "/coach (unavailable)");
  expect(await stored()).toBe(tokenB);
  // only "Remove from this device" removes it
  await phone.getByRole("button", { name: "Remove from this device" }).click();
  await phone.getByRole("button", { name: "Remove from this device" }).click();
  await expect(phone.getByText("No coach link on this device.")).toBeVisible();
  expect(await stored()).toBeNull();
  expect(problems).toEqual([]);
  await phone.close();
});

test("the coach's page without network: entries wait, the start says so and comes back, reloads on its own", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "U14 Offline-Test" });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Olli", last_name: "Offline",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const weekday = (new Date().getUTCDay() + 6) % 7;
  for (const wd of [weekday, (weekday + 6) % 7]) {
    await api("POST", "/attendance/schedules", { group_id: group.id, weekday: wd, start_time: "17:00",
      end_time: "18:30", valid_from: daysAgo(30) });
  }
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  // without the service worker: requests that pass through it escape page.route (Playwright), and it keeps no API
  // answers anyway (public/coach-sw.js; tested in src/coachSw.test.ts)
  const context = await browser.newContext({ viewport: PHONE, serviceWorkers: "block" });
  const phone = await context.newPage();
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Olli" })).toBeVisible();
  // saving without network: it waits on the phone
  await phone.route("**/api/v1/public/coach/session/save", (route) => route.abort());
  await phone.locator("button.row.open").first().click();
  await phone.getByRole("button", { name: "Everybody else present" }).click();
  await phone.getByRole("button", { name: "Save" }).click();
  await expect(phone.getByRole("status")).toHaveText(/saved on this phone/);
  // a server error does not drop it either
  await phone.unroute("**/api/v1/public/coach/session/save");
  await phone.route("**/api/v1/public/coach/session/save", (route) => route.fulfill({ status: 503, body: "{}" }));
  await phone.getByRole("button", { name: "Try again" }).click();
  await expect(phone.getByText("1 entry waits on this phone")).toBeVisible();
  // started without network: the waiting entries and a retry, not an empty page
  await phone.route("**/api/v1/public/coach/start", (route) => route.abort());
  await phone.reload();
  await expect(phone.getByText("1 entry waits on this phone")).toBeVisible();
  await expectNoOverflow(phone, "/coach (offline start)");
  await phone.unroute("**/api/v1/public/coach/start");
  await phone.unroute("**/api/v1/public/coach/session/save");
  await phone.getByRole("button", { name: "Try again" }).click();
  await expect(phone.getByRole("status")).toHaveText("1 saved entry sent.");
  // back to the front: the start is asked again
  const again = phone.waitForRequest("**/api/v1/public/coach/start");
  await phone.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await again;
  expect(problems.filter((p) => !p.includes("503") && !p.includes("ERR_FAILED"))).toEqual([]);
  await context.close();
});

test("the coach's page asks for the day again after midnight", async ({ admin, api, browser }) => {
  void admin;
  const group = await api<{ id: number }>("POST", "/groups", { name: "U16 Midnight-Test" });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Mia", last_name: "Midnight",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const now = new Date();
  await phone.clock.install({ time: new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 58) });
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Mia" })).toBeVisible();
  const again = phone.waitForRequest("**/api/v1/public/coach/start");
  await phone.clock.runFor("03:00");
  await again;
  await phone.close();
});

const ADMIN_PAGES = ["/admin/members", "/admin/members/new", "/admin/members/archive", "/admin/families", "/admin/structure", "/admin/fees/runs",
  "/admin/fees/open", "/admin/fees/import", "/admin/fees/rates", "/admin/fees/settings", "/admin/portal", "/admin/consents", "/admin/messages",
  "/admin/messages/settings", "/admin/settings", "/admin/settings/account", "/admin/settings/look",
  "/admin/settings/modules", "/admin/settings/terms", "/admin/settings/privacy", "/admin/settings/backup", "/admin/settings/import", "/admin/settings/setup",
  "/admin/settings/api", "/admin/homepage", "/admin/attendance", "/admin/attendance/plan", "/admin/attendance/links",
  "/admin/attendance/statistics", "/admin/attendance/settings", "/admin/pettycash", "/admin/pettycash/boxes",
  "/admin/pettycash/report", "/admin/pettycash/settings", "/admin/coachpay", "/admin/coachpay/confirm",
  "/admin/coachpay/rates", "/admin/coachpay/people", "/admin/coachpay/settings", "/admin/competitions",
  "/admin/competitions/evaluation", "/admin/competitions/records", "/admin/competitions/disciplines",
  "/admin/competitions/settings", "/admin/badges", "/admin/badges/settings", "/admin/training", "/admin/training/exercises", "/admin/training/templates",
  "/admin/training/season", "/admin/training/statistics", "/admin/training/settings", "/admin/donations", "/admin/donations/receipts",
  "/admin/donations/donors", "/admin/donations/settings",
  "/admin/workhours", "/admin/workhours/hours", "/admin/workhours/year", "/admin/workhours/links", "/admin/workhours/settings",
  "/admin/honours", "/admin/honours/given", "/admin/honours/types", "/admin/honours/settings",
  "/admin/assembly", "/admin/assembly/bodies", "/admin/assembly/settings",
  "/admin/facilities", "/admin/facilities/bookings", "/admin/facilities/inventory",
  "/admin/facilities/keys", "/admin/facilities/facilities", "/admin/facilities/settings",
  "/admin/qualifications", "/admin/qualifications/types", "/admin/qualifications/settings",
  "/admin/memberarea", "/admin/memberarea/settings"];

test("no sideways scrolling and no errors on the main pages (phone)", async ({ admin, api }) => {
  test.setTimeout(ADMIN_PAGES.length * 2_000); // the list grows with every module
  await api("PATCH", "/club/modules", { pettycash: true, coachpay: true, competitions: true, training: true, donations: true,
    workhours: true, honours: true, assembly: true, facilities: true, qualifications: true, memberarea: true,
    badges: true }); // off by default
  await admin.setViewportSize(PHONE);
  for (const path of ADMIN_PAGES) {
    await admin.goto(path);
    await expect(admin.locator("main h1").first()).toBeVisible();
    await expectNoOverflow(admin, path);
  }
  for (const path of ["/", "/admin/login", "/join#nothing-here-0000000000000000000000000"]) {
    await admin.goto(path);
    await admin.waitForLoadState("networkidle");
    await expectNoOverflow(admin, path);
  }
});

test("the watch catches CSP violations", async ({ page, problems }) => {
  await page.goto("/admin/login");
  await page.evaluate(() => {
    const img = document.createElement("img");
    img.src = "https://example.invalid/tracker.png"; // img-src 'self' data: only
    document.body.append(img);
  });
  await expect.poll(() => problems.some((p) => p.includes("CSP violation: img-src"))).toBe(true);
  problems.length = 0; // seen: the guard works
});

const WEBSITE_TABS = ["review", "pages", "calendar", "blog", "photos", "coaches", "design"];

test("the website: every tab of its administration and its public pages (phone)", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { homepage: true });
  try {
    const made = await api<{ id: number; slug: string }>("POST", "/homepage/pages", { title: "Fußball",
      body: "Training **dienstags** um 17 Uhr." });
    const pages = await api<{ items: { id: number; updated_at: string }[] }>("GET", "/homepage/pages");
    const current = pages.items.find((p) => p.id === made.id);
    await api("POST", "/homepage/status", { kind: "page", id: made.id, status: "published",
      updated_at: current?.updated_at });
    await admin.setViewportSize(PHONE);
    for (const tab of WEBSITE_TABS) {
      await admin.goto(`/admin/homepage/${tab}`);
      await expect(admin.locator("main h1").first()).toBeVisible();
      await admin.waitForLoadState("networkidle");
      await expectNoOverflow(admin, `/admin/homepage/${tab}`);
    }
    for (const path of ["/", `/${made.slug}`]) {
      await admin.goto(path);
      await admin.waitForLoadState("networkidle");
      await expectNoOverflow(admin, path);
    }
    await expect(admin.getByText("dienstags").first()).toBeVisible(); // the page, rendered from Markdown
  } finally {
    await api("PATCH", "/club/modules", { homepage: false });
  }
});

// A small receipt: one empty page with a correct cross-reference table (the server reads PDFs strictly).
function tinyPdf(): Buffer {
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"];
  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((o, i) => {
    offsets.push(out.length);
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, "latin1");
}
const RECEIPT = tinyPdf();

test("petty cash in a Swiss club: amounts in francs, a wrong opening balance blocks saving (phone)", async ({ admin, api }) => {
  // no entries yet in this club: the currency can change and go back
  await api("PATCH", "/club/modules", { pettycash: true });
  const name = `Kiosk CH ${Date.now()}`;
  try {
    await api("PUT", "/club/currency", { currency: "CHF" });
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/pettycash/boxes");
    await admin.getByRole("button", { name: "New cash box" }).click();
    await admin.getByLabel("Name").fill(name);
    const opening = admin.getByLabel("Opening balance (CHF)");
    await opening.fill("12,3,4");
    await expect(opening).toHaveAttribute("aria-invalid", "true");
    await expect(admin.getByText("Not an amount, e.g. 50 or 50.00.")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Save" })).toBeDisabled();
    await opening.fill("1'234.50");
    await expect(opening).toHaveAttribute("aria-invalid", "false");
    await expect(admin.getByText("Nobody keeps this box yet: name at least one keeper.")).toBeVisible();
    await expectNoOverflow(admin, "a new box in francs");
    await admin.getByRole("button", { name: "Save" }).click();
    const row = admin.getByRole("row", { name: new RegExp(name) });
    await expect(row.getByText("CHF\u00a01'234.50").first()).toBeVisible();
    await expect(row.getByText("no keeper")).toBeVisible();
    await row.getByRole("button", { name: "Edit" }).click();
    await expect(admin.getByLabel("Opening balance (CHF)")).toHaveValue("1234.50");
    await admin.getByRole("button", { name: "Cancel" }).click();
    await row.getByRole("link", { name }).click();
    await expect(admin.getByTestId("balance")).toHaveText("CHF\u00a01'234.50");
    await expect(admin.getByLabel("Amount (CHF)")).toBeVisible();
    await expectNoOverflow(admin, "the cash book in francs");
  } finally {
    const boxes = await api<{ items: { id: number; name: string }[] }>("GET", "/pettycash/boxes?closed=true");
    for (const b of boxes.items.filter((x) => x.name === name)) await api("DELETE", `/pettycash/boxes/${b.id}`);
    await api("PUT", "/club/currency", { currency: "EUR" });
    await api("PATCH", "/fees/settings", { direct_debit: true });
  }
});

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`petty cash: book with a receipt, reverse, count the cash (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { pettycash: true });
    const box = await api<{ id: number }>("POST", "/pettycash/boxes", { name: `E2E ${label} ${Date.now()}`, opening_balance: 5000 });
    await admin.setViewportSize(size);
    await admin.goto(`/admin/pettycash/book?box=${box.id}`);
    const balance = admin.getByTestId("balance");
    await expect(balance).toHaveText("€50.00");
    await admin.getByLabel("Amount (EUR)").fill("12,50");
    await admin.getByLabel("What for").fill("Bälle für die Jugend");
    await admin.getByLabel("Category").selectOption({ label: "Material" });
    await admin.locator("form.entry input[type=file]").setInputFiles({ name: "quittung.pdf", mimeType: "application/pdf", buffer: RECEIPT });
    await expect(admin.getByText("quittung.pdf")).toBeVisible();
    await expectNoOverflow(admin, "the cash book");
    await admin.getByRole("button", { name: "Book expense" }).click();
    await expect(balance).toHaveText("€37.50");
    await expect(admin.getByLabel("What for")).toHaveValue(""); // ready for the next one
    // the receipt is there; correcting means a reversal, nothing is deleted
    await admin.getByRole("button", { name: "Bälle für die Jugend" }).click();
    await expect(admin.getByRole("link", { name: "Receipt" })).toBeVisible();
    await admin.getByRole("button", { name: "Reverse", exact: true }).click();
    await admin.getByLabel("Reason").fill("wrong amount");
    await admin.getByRole("button", { name: "Book the reversal" }).click();
    await expect(balance).toHaveText("€50.00");
    await expect(admin.getByText(/Reversal of no\. 1/)).toBeVisible();
    // a cash count with a difference books it
    await admin.getByRole("button", { name: "Count the cash" }).click();
    await admin.getByLabel("Counted", { exact: true }).fill("49");
    await expect(admin.getByText("Difference to the book: -€1.00")).toBeVisible();
    await admin.getByRole("button", { name: "Record the count" }).click();
    await expect(balance).toHaveText("€49.00");
    await expect(admin.getByText(/Cash count difference \(counted/)).toBeVisible();
    await expectNoOverflow(admin, "the cash book after a count");
    // the cash book as PDF is made in the background, then saved on a click
    await admin.getByRole("button", { name: "Cash book as PDF" }).click();
    const download = admin.waitForEvent("download");
    await admin.getByRole("button", { name: "Save: Cash book as PDF" }).click();
    expect((await download).suggestedFilename()).toMatch(/^cash-book-\d{4}-\d{2}-e2e-.*\.pdf$/);
  });
}

test("petty cash: a keeper sees only their own box (phone)", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { pettycash: true });
  const login = `keeper-${Date.now()}`;
  const user = await api<{ id: number }>("POST", "/admin-users", { login, password: ADMIN.password, roles: ["pettycash"] });
  const mine = await api<{ id: number; name: string }>("POST", "/pettycash/boxes", { name: `Kiosk ${login}`, opening_balance: 1000, keeper_user_ids: [user.id] });
  await api("POST", "/pettycash/boxes", { name: `Other ${login}` });
  void admin;
  const page = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(page, problems);
  await page.goto("/admin/login");
  await page.getByLabel("Username").fill(login);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/admin\/pettycash$/); // the first page this account may open
  await expect(page.getByRole("heading", { name: mine.name })).toBeVisible(); // one box: no choice to make
  await expect(page.getByRole("link", { name: "Cash boxes" })).toHaveCount(0); // no tabs for managing
  await expect(page.getByRole("link", { name: "Members" })).toHaveCount(0);
  await expectNoOverflow(page, "the keeper's cash book");
  expect(problems).toEqual([]);
  await page.close();
});

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft"; // no break inside: 390 px must wrap it

/** A coach (with a long name) with a bank account, a rate, a session the board recorded today, one 40 days ago and
 * one the coach added on the phone today. */
async function coachPaySetup(api: <T = Record<string, unknown>>(m: string, p: string, d?: unknown) => Promise<T>, label: string) {
  await api("PATCH", "/club/modules", { coachpay: true, attendance: true });
  await api("PATCH", "/coachpay/settings", { period: "month" });
  await api("PATCH", "/fees/settings", CREDITOR);
  const today = new Date().toISOString().slice(0, 10);
  const past = daysAgo(40);
  const group = await api<{ id: number; name: string }>("POST", "/groups", { name: `Pay ${label} ${Date.now()}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Paula", last_name: `Pay${label}${LONG}`,
    joined_on: "2020-01-01", iban: "DE02120300000000202051", account_holder: "Paula Pay",
    groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/coachpay/rates", { scope: "group", scope_id: group.id, role: "coach", unit: "session", amount: 2500, valid_from: "2020-01-01" });
  for (const day of [today, past]) {
    await api("POST", "/attendance/session", { group_id: group.id, day, start_time: "08:00", end_time: "09:30",
      entries: [{ member_id: coach.id, status: "present" }] });
  }
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const token = link.path.split("#")[1] ?? "";
  await api("POST", "/public/coach/session/save", { token, group_id: group.id, day: today, client_key: `e2e-${label}-key`,
    start_time: "12:00", end_time: "13:00", entries: [{ member_id: coach.id, status: "present" }] });
  return { group, coach, link, today, past };
}

/** One run per period: clear what earlier tests left for the month of `day`, then make the draft. */
async function freshRun(api: Api, day: string): Promise<{ id: number }> {
  const runs = await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/coachpay/runs");
  for (const r of runs.items.filter((x) => x.period_start.slice(0, 7) === day.slice(0, 7))) {
    if (r.status === "draft") await api("DELETE", `/coachpay/runs/${r.id}`);
    if (r.status === "final") await api("POST", `/coachpay/runs/${r.id}/cancel`, { reason: "e2e" });
  }
  return api<{ id: number }>("POST", "/coachpay/runs", { day });
}

test("coach payments: confirm a coach's session, correct, finalize an ended month, transfer file (desktop)", async ({ admin, api }) => {
  const { group, today, past } = await coachPaySetup(api, "D");
  const draft = await freshRun(api, today);
  await admin.setViewportSize(DESKTOP);
  await admin.goto(`/admin/coachpay/runs?run=${draft.id}`);
  await expect(admin.getByText(/session added by a coach waits for confirmation/)).toBeVisible();
  await expect(admin.getByText(/The period runs until/)).toBeVisible(); // not final before it has ended
  await expect(admin.getByRole("button", { name: /^Make final/ })).toBeDisabled();
  await admin.getByRole("link", { name: "Confirm sessions" }).click();
  await expect(admin).toHaveURL(/\/admin\/coachpay\/confirm/);
  await admin.getByRole("checkbox", { name: new RegExp(group.name) }).check();
  await admin.getByRole("button", { name: /^Confirm 1$/ }).click();
  await expect(admin.getByRole("checkbox", { name: new RegExp(group.name) })).toHaveCount(0);
  await admin.goto(`/admin/coachpay/runs?run=${draft.id}`);
  const person = admin.getByRole("button", { name: /Paula PayD.*2 sessions/ });
  await expect(person).toContainText("€50.00");
  await person.click();
  await admin.getByRole("button", { name: "Correct", exact: true }).click();
  await admin.getByLabel("Amount (minus to take off)").fill("-5");
  await admin.getByLabel("Reason").fill("left early");
  await admin.getByRole("button", { name: "Add", exact: true }).click();
  await expect(person).toContainText("€45.00");
  await expectNoOverflow(admin, "a coach payment run");
  // an ended month is made final
  const ended = await freshRun(api, past);
  await admin.goto(`/admin/coachpay/runs?run=${ended.id}`);
  await expect(admin.getByRole("button", { name: /Paula PayD/ })).toContainText("€25.00");
  await admin.getByRole("button", { name: /^Make final/ }).click();
  await expect(admin.locator(".state.final").first()).toBeVisible();
  await expect(admin.getByText("The transfer file was not downloaded yet.")).toBeVisible();
  const download = admin.waitForEvent("download");
  await admin.getByRole("button", { name: "SEPA transfer file" }).click();
  expect((await download).suggestedFilename()).toMatch(/^coach-payments-\d{4}-\d{2}-\d+\.xml$/);
  await expect(admin.getByText(/Transfer file last downloaded on .* by anna/)).toBeVisible();
});

test("coach payments: every tab, a long name and the coach's own payments on the phone", async ({ admin, api, browser }) => {
  const { link, today } = await coachPaySetup(api, "P");
  await admin.setViewportSize(PHONE);
  for (const tab of ["runs", "confirm", "rates", "people", "settings"]) {
    await admin.goto(`/admin/coachpay/${tab}`);
    await expect(admin.locator("main h1").first()).toBeVisible();
    await expectNoOverflow(admin, `/admin/coachpay/${tab}`);
  }
  const draft = await freshRun(api, today);
  await admin.goto(`/admin/coachpay/runs?run=${draft.id}`);
  await admin.getByRole("button", { name: /Paula PayP/ }).click();
  await expect(admin.getByRole("button", { name: "Statement (PDF)" })).toBeVisible();
  await expectNoOverflow(admin, "a run with a long name (phone)");
  await admin.goto("/admin/coachpay/people");
  await expect(admin.getByText(`Paula PayP${LONG}`)).toBeVisible();
  await expectNoOverflow(admin, "allowances with a long name (phone)");
  await admin.getByRole("button", { name: "Record the declaration" }).first().click();
  await expectNoOverflow(admin, "declaration form");
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.getByRole("button", { name: "Payments" }).click();
  await expect(phone.getByText("waits for confirmation")).toBeVisible();
  await expect(phone.getByText("My payments")).toBeVisible();
  await expectNoOverflow(phone, "/coach (payments)");
  expect(problems).toEqual([]);
  await phone.close();
});

/** A bank statement (camt.053.001.08) with one credit that names `reference`. */
function camt(amount: string, reference: string, name: string, text = "Beitrag"): string {
  const ns = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08";
  const day = daysAgo(1);
  return `<?xml version="1.0" encoding="UTF-8"?><Document xmlns="${ns}"><BkToCstmrStmt><GrpHdr><MsgId>E2E</MsgId></GrpHdr>
<Stmt><Id>S</Id><Acct><Id><IBAN>DE02120300000000202051</IBAN></Id><Ccy>EUR</Ccy></Acct><Ntry><Amt Ccy="EUR">${amount}</Amt>
<CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>${day}</Dt></BookgDt><ValDt><Dt>${day}</Dt></ValDt>
<AcctSvcrRef>E2E-${reference}</AcctSvcrRef><NtryDtls><TxDtls><Refs><EndToEndId>NOTPROVIDED</EndToEndId></Refs>
<RltdPties><Dbtr><Pty><Nm>${name}</Nm></Pty></Dbtr></RltdPties><RmtInf><Ustrd>${text}</Ustrd><Strd><CdtrRefInf>
<Ref>${reference}</Ref></CdtrRefInf></Strd></RmtInf></TxDtls></NtryDtls></Ntry></Stmt></BkToCstmrStmt></Document>`;
}

// last: a final run locks the currency, which the Swiss test above changes for a while
test("open items: record a payment, read a bank statement, the member's account (desktop and phone)", async ({ admin, api }) => {
  await api("PATCH", "/fees/settings", CREDITOR);
  const rates = await api<{ items: unknown[] }>("GET", "/fees/rates");
  if (!rates.items.length) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  const ida = await api<{ id: number }>("POST", "/members", { first_name: "Ida", last_name: "Offen", joined_on: "2020-01-01" });
  const draft = await api<{ id: number }>("POST", "/fees/runs", { period_start: "2024-01-01" });
  // the first TARGET business day the server takes (it names it when refused)
  let when = daysAgo(-5);
  for (let i = 0; i < 6; i++) {
    const r = await admin.request.post(`/api/v1/fees/runs/${draft.id}/finalize`, { data: { collection_date: when }, headers: { "X-Vereinsheim": "1" } });
    if (r.status() === 200) break;
    const body = (await r.json()) as { args?: string[] };
    when = body.args?.[0] ?? daysAgo(-6 - i);
  }
  const owed = await api<{ items: { item_id: number; reference: string; payer_name: string }[] }>("GET", "/payments/claims?state=owed&q=Ida%20Offen");
  const claim = owed.items[0]!;
  expect(claim.reference).toMatch(/^RF/);

  await admin.setViewportSize(DESKTOP);
  await admin.goto("/admin/fees/open");
  await admin.getByRole("link", { name: "Ida Offen" }).first().click();
  await admin.getByRole("button", { name: "Record payment" }).click();
  await admin.getByLabel("Amount", { exact: true }).fill("20");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.locator(".claim .state.part")).toBeVisible();
  await expectNoOverflow(admin, "the open items");

  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/fees/open");
  await expect(admin.getByRole("link", { name: "Ida Offen" }).first()).toBeVisible();
  await expectNoOverflow(admin, "the open items (phone)");
  // the claim with its history at phone size, a long note without spaces included (review finding 12)
  await admin.getByRole("link", { name: "Ida Offen" }).first().click();
  await admin.getByRole("button", { name: "Record payment" }).click();
  await admin.getByLabel("Amount", { exact: true }).fill("1");
  await admin.getByLabel("Note").fill("Bareinzahlung-am-Vereinsheim-nach-dem-Training-ohne-ein-einziges-Leerzeichen-dazwischen");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.locator(".claim .entries tbody tr")).toHaveCount(2);
  await expectNoOverflow(admin, "the claim with a long note (phone)");
  await admin.getByRole("button", { name: "Undo" }).last().click();
  await admin.getByRole("button", { name: "Yes, undo" }).click();
  await expect(admin.locator(".claim .entries tbody tr")).toHaveCount(3);
  await admin.goto("/admin/fees/import");
  await admin.getByLabel("File").setInputFiles({ name: "auszug.xml", mimeType: "application/xml", buffer: Buffer.from(camt("40.00", claim.reference, "Ida Offen",
    "Mitgliedsbeitrag-erstes-Halbjahr-mit-Verwendungszweck-der-sehr-lang-ist-und-keine-Leerzeichen-enthaelt")) });
  await admin.getByRole("button", { name: "Read" }).click();
  await admin.getByRole("button", { name: "Book 1 entry" }).click();
  await expect(admin.getByText("booked", { exact: true }).first()).toBeVisible();
  await expectNoOverflow(admin, "the bank statement (phone)");
  const after = await api<{ state: string; open_cents: number }>("GET", `/payments/claims/${claim.item_id}`);
  expect(after).toMatchObject({ state: "paid", open_cents: 0 });

  await admin.goto(`/admin/members/${ida.id}`);
  await expect(admin.getByRole("heading", { name: "Account" })).toBeVisible();
  await expect(admin.locator(".account .state.paid").first()).toBeVisible();
  await expectNoOverflow(admin, "the member's account (phone)");
  await admin.goto("/admin/fees/settings");
  await expect(admin.getByRole("heading", { name: "Payments and returns" })).toBeVisible();
  await expectNoOverflow(admin, "the payment settings (phone)");
});

// --- competitions ------------------------------------------------------------------------------------------------------

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`competitions: a new competition, a result with a medal, evaluation and records (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { competitions: true });
    const stamp = Date.now();
    const group = await api<{ id: number }>("POST", "/groups", { name: `Sprint ${label} ${stamp}` });
    await api("POST", "/members", { first_name: "Svea", last_name: `Sprinter${label}`, birth_date: "2015-04-01",
      joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
    await api("POST", "/competitions/disciplines", { name: `60 m ${label} ${stamp}`, measure: "time", decimals: 2 });
    await admin.setViewportSize(size);
    await admin.goto("/admin/competitions");
    await admin.getByRole("button", { name: "New competition" }).click();
    await admin.getByLabel("Name of the competition").fill(`Hallensportfest ${label} ${stamp}`);
    await admin.getByLabel("First day").fill(daysAgo(2));
    await admin.locator("form").getByLabel("Group").first().selectOption({ label: `Sprint ${label} ${stamp}` });
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("heading", { name: `Hallensportfest ${label} ${stamp}` })).toBeVisible();
    await expectNoOverflow(admin, "a competition");
    await admin.getByRole("button", { name: "Enter a start" }).click();
    await admin.getByLabel("Who starts").selectOption({ label: `Svea Sprinter${label}` });
    await admin.getByLabel("Discipline").selectOption({ label: `60 m ${label} ${stamp}` });
    await admin.getByLabel("Place").fill("1");
    await admin.getByLabel("Result").fill("9,87");
    await admin.getByLabel("Entry fee").fill("5");
    await expectNoOverflow(admin, "the entry form");
    await admin.getByRole("button", { name: "Save" }).click();
    const row = admin.getByRole("button", { name: `Edit the entry of Svea Sprinter${label}` });
    await expect(row).toContainText("9.87");
    await expect(row).toContainText("PB");
    await expect(row).toContainText("U12");
    await expect(admin.getByText("Entry fees together: €5.00 (for information)")).toBeVisible();
    // a wrong result is refused with the server's text
    await row.click();
    await admin.getByLabel("Result").fill("9.876");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("alert")).toContainText("2 decimals");
    await admin.getByRole("button", { name: "Cancel" }).first().click();
    await admin.getByRole("link", { name: "Evaluation" }).click();
    await expect(admin.getByRole("button", { name: `Svea Sprinter${label}` })).toBeVisible();
    await admin.getByRole("button", { name: `Svea Sprinter${label}` }).click();
    await expect(admin.getByText(`60 m ${label} ${stamp}: 9.87`)).toBeVisible();
    await expectNoOverflow(admin, "the evaluation");
    await admin.getByRole("link", { name: "Club records" }).click();
    await expect(admin.getByRole("heading", { name: `60 m ${label} ${stamp}` })).toBeVisible();
    await expectNoOverflow(admin, "the club records");
    // files are made in the background, then saved on a click (review of competitions, finding 12)
    await admin.getByRole("button", { name: "Club records as Excel" }).click();
    const download = admin.waitForEvent("download");
    await admin.getByRole("button", { name: "Save: Club records as Excel" }).click();
    expect((await download).suggestedFilename()).toBe("club-records.xlsx");
  });
}

test("competitions on the coach's phone: enter a start and a result for the own group", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { competitions: true });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `U14 Wettkampf ${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Wiebke", last_name: "Wettkampf",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/members", { first_name: "Jonas", last_name: `Jumper${stamp}`, birth_date: "2013-03-03",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
  await api("POST", "/competitions/disciplines", { name: `Weitsprung ${stamp}`, measure: "distance", unit: "m", decimals: 2 });
  await api("POST", "/competitions/events", { name: `Kreismeisterschaft ${stamp}`, start_date: daysAgo(1), group_id: group.id });
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Wiebke" })).toBeVisible();
  await phone.getByRole("button", { name: "Competitions", exact: true }).click();
  await phone.getByRole("button", { name: new RegExp(`Kreismeisterschaft ${stamp}`) }).click();
  await expectNoOverflow(phone, "the coach's competition");
  await phone.getByRole("button", { name: "Enter a start" }).click();
  await phone.getByLabel("Who starts").selectOption({ label: `Jonas Jumper${stamp}` });
  await phone.getByLabel("Discipline").selectOption({ label: `Weitsprung ${stamp}` });
  await phone.getByLabel("Place").fill("3");
  await phone.getByLabel("Result (m)").fill("4,12");
  await phone.getByRole("button", { name: "Save" }).click();
  await expect(phone.getByRole("button", { name: `Edit the entry of Jonas Jumper${stamp}` })).toContainText("4.12 m");
  await expect(phone.getByText("Entry fee")).toHaveCount(0); // fees stay with the board
  await phone.getByRole("button", { name: "All competitions" }).click();
  await phone.getByRole("button", { name: "Statistics", exact: true }).last().click();
  await expect(phone.getByText(`Jonas Jumper${stamp}`)).toBeVisible();
  await expectNoOverflow(phone, "the coach's competition statistics");
  expect(problems).toEqual([]);
  await phone.close();
});

test("competitions with long names stay inside 390 px, in the administration and on the coach's phone", async ({ admin, api, browser }) => {
  // review of competitions, finding 8: names without a place to break must wrap, places of any width fit
  await api("PATCH", "/club/modules", { competitions: true });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `Gruppe${LONG}${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Lang", last_name: `Trainer${LONG}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const athlete = await api<{ id: number }>("POST", "/members", { first_name: "Langname", last_name: `Athlet${LONG}${stamp}`,
    birth_date: "2012-02-02", joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
  const discipline = await api<{ id: number }>("POST", "/competitions/disciplines", { name: `Disziplin${LONG}${stamp}`, measure: "time", decimals: 2 });
  const event = await api<{ id: number }>("POST", "/competitions/events", { name: `Wettkampf${LONG}${stamp}`, start_date: daysAgo(1),
    group_id: group.id, place: `Ort${LONG}` });
  await api("POST", "/competitions/entries", { event_id: event.id, member_id: athlete.id, discipline_id: discipline.id,
    category: `Kategorie${LONG}`, state: "started", place: 12345, result: "1:02:03.45" });
  await api("POST", "/competitions/teams", { event_id: event.id, name: `Mannschaft${LONG}`, member_ids: [athlete.id] });
  await admin.setViewportSize(PHONE);
  for (const path of [`/admin/competitions?event=${event.id}`, "/admin/competitions", "/admin/competitions/evaluation",
    "/admin/competitions/records", "/admin/competitions/disciplines"]) {
    await admin.goto(path);
    await admin.waitForLoadState("networkidle");
    await expectNoOverflow(admin, path);
  }
  await admin.goto(`/admin/competitions?event=${event.id}`);
  await admin.getByRole("button", { name: new RegExp(`Edit the entry of Langname Athlet`) }).click();
  await expectNoOverflow(admin, "the entry form with long names");
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.getByRole("button", { name: "Competitions", exact: true }).click();
  await expectNoOverflow(phone, "the coach's competitions");
  await phone.getByRole("button", { name: new RegExp(`Wettkampf${LONG}${stamp}`) }).click();
  await expectNoOverflow(phone, "the coach's competition");
  await phone.getByRole("button", { name: "All competitions" }).click();
  await phone.getByRole("button", { name: "Statistics", exact: true }).last().click();
  await expect(phone.getByText(`Langname Athlet${LONG}${stamp}`)).toBeVisible();
  await expectNoOverflow(phone, "the coach's statistics");
  expect(problems).toEqual([]);
  await phone.close();
});

test("a changed IBAN asks: same mandate or a new one (phone)", async ({ admin, api }) => {
  await api("PATCH", "/fees/settings", CREDITOR);
  const signed = daysAgo(30);
  const m = await api<{ id: number; mandate_ref: string }>("POST", "/members", { first_name: "Mia", last_name: `Mandat${LONG}`,
    joined_on: "2020-01-01", iban: "DE89370400440532013000", account_holder: "Mia Mandat", mandate_signed_on: signed });
  await admin.setViewportSize(PHONE);
  await admin.goto(`/admin/members/${m.id}`);
  await admin.getByLabel("IBAN", { exact: true }).fill("DE62370400440532013001");
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeVisible();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByRole("alert").filter({ hasText: "Choose whether the mandate" })).toBeVisible();
  await expectNoOverflow(admin, "the mandate choice (phone)");
  // a new mandate needs a new reference: the server says so
  await admin.getByLabel("New mandate signed").check();
  await admin.getByLabel("Mandate signed on").fill(daysAgo(1));
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText("A new mandate needs a new mandate reference")).toBeVisible();
  await admin.getByLabel("Same mandate, other details").check();
  await admin.getByLabel("Mandate signed on").fill(signed);
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText("Saved")).toBeVisible();
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeHidden();
  // the new mandate: new reference and signature day
  await admin.getByLabel("Mandate reference").fill(`${m.mandate_ref}-NEU`);
  await admin.getByLabel("Mandate signed on").fill(daysAgo(1));
  await admin.getByLabel("New mandate signed").check();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect.poll(async () => (await api<{ mandate_ref: string }>("GET", `/members/${m.id}`)).mandate_ref).toBe(`${m.mandate_ref}-NEU`);
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeHidden();
  await expectNoOverflow(admin, "the member after a new mandate (phone)");
  // another new mandate with the signature day untouched: asked once, then the unchanged day is sent along
  await admin.getByLabel("Mandate reference").fill(`${m.mandate_ref}-NEU2`);
  await admin.getByLabel("New mandate signed").check();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByRole("alert").filter({ hasText: "same signature day" })).toBeVisible();
  await expectNoOverflow(admin, "the question about the signature day (phone)");
  expect((await api<{ mandate_ref: string }>("GET", `/members/${m.id}`)).mandate_ref).toBe(`${m.mandate_ref}-NEU`);
  await admin.getByLabel("The new mandate was signed on").check();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect.poll(async () => (await api<{ mandate_ref: string }>("GET", `/members/${m.id}`)).mandate_ref).toBe(`${m.mandate_ref}-NEU2`);
  // an earlier signature day alone is a correction, a later one may be a new mandate
  await admin.getByLabel("Mandate signed on").fill(signed);
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeHidden();
  await admin.getByLabel("Mandate signed on").fill(daysAgo(0));
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeVisible();
  await admin.getByLabel("Mandate signed on").fill(daysAgo(1));
  // the IBAN was removed, the mandate kept: entering one asks too
  await api("PATCH", `/members/${m.id}`, { iban: null });
  await admin.reload();
  await admin.getByLabel("IBAN", { exact: true }).fill("DE62370400440532013001");
  await expect(admin.getByRole("group", { name: "What changed?" })).toBeVisible();
});

test("amendment details show on the member and in the run, not in a cancelled one (phone)", async ({ admin, api }) => {
  // the answers are completed here: real details would need final runs on the shared server first
  await api("PATCH", "/fees/settings", CREDITOR);
  const rates = await api<{ items: { department_id: number | null }[] }>("GET", "/fees/rates");
  if (!rates.items.some((r) => r.department_id === null)) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Ada", last_name: `Angabe${LONG}`, joined_on: "2020-01-01",
    iban: "DE89370400440532013000", account_holder: "Ada Angabe", mandate_signed_on: daysAgo(30) });
  const kinds = ["mandate_ref", "account", "creditor_id", "creditor_name"];
  await admin.route(`**/api/v1/members/${m.id}`, async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, json: { ...(await answer.json()), mandate_amendment: kinds } });
  });
  await admin.setViewportSize(PHONE);
  await admin.goto(`/admin/members/${m.id}`);
  await expect(admin.locator('[data-test="mandate-amendment"]')).toContainText("earlier mandate reference, new account (SMNDA)");
  await expectNoOverflow(admin, "the pending amendment on the member (phone)");

  const drafts = async () => {
    const all = await api<{ items: { id: number; status: string; period_start: string }[] }>("GET", "/fees/runs");
    for (const run of all.items.filter((r) => r.status === "draft" && r.period_start === "2026-01-01")) {
      await api("DELETE", `/fees/runs/${run.id}`);
    }
  };
  await drafts();
  try {
    const run = await api<{ id: number }>("POST", "/fees/runs", { period_start: "2026-01-01", unfinished_ok: true });
    let status = "draft";
    await admin.route(`**/api/v1/fees/runs/${run.id}`, async (route) => {
      const answer = await route.fetch();
      const body = (await answer.json()) as { items: { payer_member_id: number }[] };
      const items = body.items.map((i) => (i.payer_member_id === m.id ? { ...i, amendment: kinds } : i));
      await route.fulfill({ response: answer, json: { ...body, status, amended: 1, items } });
    });
    await admin.goto(`/admin/fees/runs?run=${run.id}`);
    await expect(admin.locator('[data-test="amended"]')).toContainText("1 direct debit will tell the bank");
    await expect(admin.locator('[data-test="item-amendment"]')).toHaveText(/^Amendment details: earlier mandate reference, new account/);
    await expectNoOverflow(admin, "a draft with amendment details (phone)");
    await admin.locator('[data-test="item-amendment"]').scrollIntoViewIfNeeded();
    status = "cancelled"; // its details count as never delivered
    await admin.goto(`/admin/fees/runs?run=${run.id}`);
    await expect(admin.getByText("Ada Angabe").first()).toBeVisible();
    await expect(admin.locator('[data-test="amended"], [data-test="item-amendment"]')).toHaveCount(0);
  } finally {
    await drafts();
  }
});

/** Leaving a page with unsaved input asks in the browser's dialog, as on the member form; elsewhere one is a fault. */
async function answerDialog(page: Page, accept: boolean, leave: () => Promise<void>): Promise<void> {
  page.removeAllListeners("dialog");
  const asked = page.waitForEvent("dialog").then((d) => (accept ? d.accept() : d.dismiss()));
  await Promise.all([asked, leave()]);
}

/** A link for members leads to the public site's address; the test's server is the same one on another port. */
function pathOf(link: string | null): string {
  const { pathname, hash } = new URL(link ?? "");
  return `${pathname}${hash}`;
}

/** Today's weekday as the server counts it (0 Monday … 6 Sunday). */
function weekdayToday(): number {
  return (new Date().getUTCDay() + 6) % 7;
}

test("training plan: a new exercise, today's session planned from the library, feedback, statistics (desktop)", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { training: true, attendance: true });
  const stamp = Date.now();
  await api("PATCH", "/training/settings", { participant_feedback: true });
  const group = await api<{ id: number }>("POST", "/groups", { name: `Turnzwerge ${stamp}` });
  await api("POST", "/attendance/schedules", { group_id: group.id, weekday: weekdayToday(), start_time: "16:00", end_time: "17:00", valid_from: daysAgo(30) });
  await admin.setViewportSize(DESKTOP);
  await admin.goto("/admin/training/exercises");
  await admin.getByRole("button", { name: "New exercise" }).click();
  await admin.getByLabel("Title").fill(`Balancieren ${stamp}`);
  await admin.getByLabel("Description").fill("Over the **bench**, then the beam.");
  await admin.getByLabel("Tags (separated by commas)").fill("balance, kids");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.locator(".exercise strong", { hasText: "bench" })).toBeVisible(); // Markdown made on the server
  await admin.goto("/admin/training");
  await admin.getByLabel("Group").selectOption({ label: `Turnzwerge ${stamp}` });
  await admin.getByRole("button", { name: new RegExp(`Turnzwerge ${stamp} · 16:00–17:00`) }).click();
  await admin.getByLabel("Find an exercise").fill(`Balancieren ${stamp}`);
  await admin.getByRole("button", { name: `Add “Balancieren ${stamp}”` }).click();
  await admin.getByLabel("Free part (without exercise)").fill("Abschlusskreis");
  await admin.getByRole("button", { name: "Add part" }).click();
  await admin.getByRole("button", { name: "Save plan" }).click();
  await expect(admin.getByText("Saved.")).toBeVisible();
  await admin.getByLabel("4", { exact: true }).check();
  await admin.getByLabel("What worked").fill("Alles");
  await admin.getByRole("button", { name: "Save feedback" }).click();
  await expect(admin.getByText(/Feedback given on/)).toBeVisible();
  // the participants' link leads to the public site, not to the administration's own address (review 1)
  await admin.getByRole("button", { name: "Ask the participants" }).click();
  const shared = (await admin.locator("code.link").textContent()) ?? "";
  expect(shared).toMatch(/^http:\/\/[^/:]+\/feedback#/);
  expect(shared.startsWith(new URL(admin.url()).origin)).toBe(false);
  // an unsaved part is not thrown away without asking (review 9), nor by another tab of the page
  await admin.getByLabel("Free part (without exercise)").fill("Dehnen");
  await admin.getByRole("button", { name: "Add part" }).click();
  await expect(admin.getByRole("button", { name: "Move “Abschlusskreis” up" })).toBeEnabled();
  await answerDialog(admin, false, () => admin.getByRole("button", { name: "Back to the week" }).click());
  await expect(admin.locator(".title-input")).toHaveCount(2);
  await answerDialog(admin, false, () => admin.getByRole("link", { name: "Templates" }).click());
  await expect(admin.locator(".title-input")).toHaveCount(2);
  await answerDialog(admin, true, () => admin.getByRole("button", { name: "Back to the week" }).click());
  await expect(admin.getByText(/2 parts · 20 min · reported, rating 4/)).toBeVisible();
  await admin.goto("/admin/training/statistics");
  await expect(admin.getByRole("cell", { name: "balance" })).toBeVisible();
  await expectNoOverflow(admin, "the training statistics");
  // deleting asks first and says what goes with the plan (review 8)
  await admin.goto("/admin/training");
  await admin.getByLabel("Group").selectOption({ label: `Turnzwerge ${stamp}` });
  await admin.getByRole("button", { name: new RegExp(`Turnzwerge ${stamp} · 16:00–17:00`) }).click();
  await admin.getByRole("button", { name: "Delete plan" }).click();
  await expect(admin.getByText("The coach's feedback goes with it.")).toBeVisible();
  await admin.getByRole("button", { name: "Cancel" }).click();
  await expect(admin.locator(".title-input")).toHaveValue("Abschlusskreis");
  await admin.getByRole("button", { name: "Delete plan" }).click();
  await admin.getByRole("button", { name: "Delete plan" }).click(); // the one that asks takes its place
  await expect(admin.getByText("no plan yet")).toBeVisible();
});

test("training with long names at 390 px: the administration, the coach's phone and the participants' page", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { training: true, attendance: true });
  await api("PATCH", "/training/settings", { participant_feedback: true });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `Gruppe${LONG}${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Trude", last_name: `Training${LONG}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/attendance/schedules", { group_id: group.id, weekday: weekdayToday(), start_time: "18:00", end_time: "19:30", valid_from: daysAgo(30) });
  await api("POST", "/training/exercises", { title: `Übung${LONG}${stamp}`, description: `Text${LONG}`, equipment: `Material${LONG}`, tags: [`Tag${LONG.slice(0, 30)}`], minutes: 15 });
  await api("POST", "/training/templates", { name: `Vorlage${LONG}${stamp}`, items: [{ phase: "main", title: `Teil${LONG}`, minutes: 30 }] });
  await admin.setViewportSize(PHONE);
  for (const tab of ["", "/exercises", "/templates", "/season", "/statistics", "/settings"]) {
    await admin.goto(`/admin/training${tab}`);
    await admin.waitForLoadState("networkidle");
    await expectNoOverflow(admin, `/admin/training${tab}`);
  }
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Trude" })).toBeVisible();
  await phone.getByRole("button", { name: "Training", exact: true }).click();
  await expectNoOverflow(phone, "the coach's sessions");
  await phone.getByRole("button", { name: new RegExp(`Gruppe${LONG}${stamp}`) }).first().click();
  await phone.getByLabel("Template").selectOption({ label: `Vorlage${LONG}${stamp}` });
  await phone.getByRole("button", { name: "Use template" }).click();
  await expect(phone.locator(".title-input")).toHaveValue(`Teil${LONG}`);
  await phone.getByLabel("Find an exercise").fill(`Übung${LONG}`);
  await phone.getByRole("button", { name: `Add “Übung${LONG}${stamp}”` }).click();
  await phone.getByRole("button", { name: "Save plan" }).click();
  await expect(phone.getByText("Saved.")).toBeVisible();
  await phone.getByRole("button", { name: `Übung${LONG}${stamp}`, exact: true }).click();
  await expect(phone.getByText(`Material${LONG}`)).toBeVisible();
  await expectNoOverflow(phone, "the coach's plan with an exercise open");
  await phone.getByLabel("5", { exact: true }).check();
  await phone.getByRole("button", { name: "Save feedback" }).click();
  await expect(phone.getByText(/Feedback given on/)).toBeVisible();
  await phone.getByRole("button", { name: "Ask the participants" }).click();
  const shared = await phone.locator("code.link").textContent();
  expect(shared).toContain("/feedback#");
  // another part of the coach's page asks while a plan is not saved (review 9)
  await phone.getByLabel("Note on the plan").fill("Hütchen");
  await answerDialog(phone, false, () => phone.getByRole("button", { name: "Attendance", exact: true }).click());
  await expect(phone.getByLabel("Note on the plan")).toHaveValue("Hütchen");
  await expectNoOverflow(phone, "the coach's plan with feedback");
  // the participants' page: no name asked, one answer per device
  const kid = await browser.newPage({ viewport: PHONE });
  await watch(kid, problems);
  await kid.goto(pathOf(shared));
  await expect(kid.getByRole("heading", { name: "How was training?" })).toBeVisible();
  await expectNoOverflow(kid, "the participants' page");
  // the keyboard shows where it is (review 21)
  await kid.locator(".stars input").first().focus();
  expect(await kid.locator(".stars label").first().evaluate((e) => getComputedStyle(e).outlineStyle)).toBe("solid");
  await kid.getByText("great").click();
  await kid.getByLabel("Anything else? (optional)").fill("Mehr Spiele");
  await kid.getByRole("button", { name: "Send" }).click();
  await expect(kid.getByRole("heading", { name: "Thank you!" })).toBeVisible();
  await kid.reload();
  await expect(kid.getByText("You answered already; sending again changes your answer.")).toBeVisible();
  expect(problems).toEqual([]);
  await kid.close();
  await phone.close();
});

test("training: typed input stays while another part is saved, a free time takes a template, the texts follow the club's address form", async ({ admin, api, browser }) => {
  void admin; // signed in for the API
  await api("PATCH", "/club/modules", { training: true, attendance: true });
  await api("PATCH", "/training/settings", { participant_feedback: true });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `Freizeit ${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Toni", last_name: `Frei${stamp}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/training/templates", { name: `Kurzplan ${stamp}`, items: [{ phase: "main", title: "Staffel", minutes: 30 }] });
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.getByRole("button", { name: "Training", exact: true }).click();
  // a time outside the attendance plan, filled from a template before anything is saved
  await phone.getByRole("button", { name: "Plan another time" }).click();
  await phone.getByRole("button", { name: "Plan it" }).click();
  await phone.getByLabel("Template").selectOption({ label: `Kurzplan ${stamp}` });
  await phone.getByRole("button", { name: "Use template" }).click();
  await expect(phone.locator(".title-input")).toHaveValue("Staffel");
  // feedback typed, then the plan saved: the feedback stays; the plan typed, then the feedback saved: the plan stays
  await phone.getByLabel("What worked").fill("Die Staffel");
  await phone.getByText("Minutes done per part").click();
  await phone.locator(".done input").fill("25");
  await phone.locator(".title-input").fill("Staffel mit Ball");
  await phone.getByRole("button", { name: "Save plan" }).click();
  await expect(phone.getByText("Saved.")).toBeVisible();
  await expect(phone.getByLabel("What worked")).toHaveValue("Die Staffel");
  await expect(phone.locator(".done input")).toHaveValue("25");
  await phone.getByLabel("Note on the plan").fill("Bälle mitbringen");
  await phone.getByRole("button", { name: "Save feedback" }).click();
  await expect(phone.getByText(/Feedback given on/)).toBeVisible();
  await expect(phone.getByLabel("Note on the plan")).toHaveValue("Bälle mitbringen");
  // parts that are not saved are not replaced without asking
  await phone.getByRole("button", { name: "Use template" }).click();
  await expect(phone.getByRole("button", { name: "Replace" })).toBeVisible();
  await phone.getByRole("button", { name: "Ask the participants" }).click();
  await expect(phone.getByLabel("Note on the plan")).toHaveValue("Bälle mitbringen");
  const shared = (await phone.locator("code.link").textContent()) ?? "";
  // German, formal by default and informal when the club says so, on the participants' and the coach's pages
  for (const [form, question, intro] of [["sie", "Wie hat es Ihnen gefallen?", "Hier planen Sie"], ["du", "Wie hat es dir gefallen?", "Plane die Einheiten deiner"]] as const) {
    await api("PATCH", "/club/texts", { address: form });
    const context = await browser.newContext({ viewport: PHONE, locale: "de-DE" });
    const page = await context.newPage();
    await watch(page, problems);
    await page.goto(pathOf(shared));
    await expect(page.getByText(question)).toBeVisible();
    await expectNoOverflow(page, `the participants' page (${form})`);
    await page.goto(link.path);
    await page.getByRole("button", { name: "Training", exact: true }).click();
    await expect(page.getByText(new RegExp(intro))).toBeVisible();
    await context.close();
  }
  await api("PATCH", "/club/texts", { address: "sie" });
  expect(problems).toEqual([]);
  await phone.close();
});

// --- privacy notice ----------------------------------------------------------------------------------------------------

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`privacy notice: answer the questions, read the draft, save, compare and publish versions (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { pettycash: true });
    await admin.setViewportSize(size);
    await admin.goto("/admin/settings/privacy");
    await expect(admin.getByText("is a template, not legal advice")).toBeVisible();
    await admin.getByLabel("Address (street, postcode, town)").fill(`Sportplatzweg 1\n12345 Beispielstadt ${label}`);
    await admin.getByLabel("E-mail for privacy questions").fill("vorstand@tsv.example.org");
    await admin.getByLabel("Hosting provider (name, seat)").fill("Hetzner Online GmbH, Gunzenhausen");
    await admin.getByLabel("Federal state of the club's seat").selectOption({ label: "Bavaria" });
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(admin.getByText("Bayerisches Landesamt für Datenschutzaufsicht").first()).toBeVisible();
    await expectNoOverflow(admin, "the questionnaire");
    // the draft in German and English, with the paragraph of a module switched on
    await admin.getByRole("button", { name: "German" }).click();
    await expect(admin.getByRole("heading", { name: /^Datenschutzerklärung/ })).toBeVisible();
    await expect(admin.getByText("Handkasse.", { exact: true })).toBeVisible();
    await admin.getByRole("button", { name: "English" }).click();
    await expect(admin.getByText("Petty cash.", { exact: true })).toBeVisible();
    await expectNoOverflow(admin, "the draft");
    const versions = admin.getByRole("region", { name: "Versions" }).locator("ul.versions > li");
    const before = await versions.count();
    await admin.getByRole("button", { name: "Save as version" }).click();
    await expect(versions).toHaveCount(before + 1);
    // an edited version, then the comparison of the two newest
    await admin.getByRole("button", { name: "Edit text" }).click();
    const box = admin.getByLabel("Edit text");
    await box.fill(`${await box.inputValue()}\nA sentence of our own (${label}).\n`);
    await admin.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(admin.getByRole("region", { name: "Preview" }).getByText(`A sentence of our own (${label}).`)).toBeVisible();
    // leaving the editor with changes asks first
    await admin.getByRole("button", { name: "Back to the generated text" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
    await expect(box).toHaveValue(new RegExp(`A sentence of our own \\(${label}\\)`));
    // an answer changed meanwhile still reaches the language that was not edited, once it is saved
    await admin.getByLabel("Phone").fill(`01234 ${label}`);
    await expect(admin.getByText("The questions above have unsaved changes")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Save as version" })).toBeDisabled();
    await expect(admin.getByRole("button", { name: "Copy prompt" })).toBeDisabled();
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(admin.getByRole("button", { name: "Copy prompt" })).toBeEnabled();
    await expect.poll(async () => (await api<{ answers: { controller_phone: string } }>("GET", "/privacy/answers")).answers.controller_phone)
      .toBe(`01234 ${label}`);
    await admin.getByRole("button", { name: "Save as version" }).click();
    await expect(versions).toHaveCount(before + 2);
    await expect(versions.first().getByText("edited", { exact: true })).toBeVisible();
    const newest = await versions.first().locator("strong").innerText();
    const older = await versions.nth(1).locator("strong").innerText();
    // the two newest are offered
    await expect(admin.getByLabel("Older version").locator("option:checked")).toHaveText(older);
    await expect(admin.getByLabel("Newer version").locator("option:checked")).toHaveText(newest);
    await admin.getByRole("button", { name: "Compare", exact: true }).click();
    await expect(admin.getByText(`+ A sentence of our own (${label}).`)).toBeVisible();
    await expectNoOverflow(admin, "the comparison");
    // the comparison follows the language; a version with itself is not compared
    await admin.getByRole("button", { name: "German" }).click();
    await expect(admin.getByText(`+ A sentence of our own (${label}).`)).toHaveCount(0);
    await expect(admin.getByText(`+ Telefon: 01234 ${label}`)).toBeVisible();
    await admin.getByRole("button", { name: "English" }).click();
    await admin.getByLabel("Older version").selectOption({ label: newest });
    await expect(admin.getByRole("button", { name: "Compare", exact: true })).toBeDisabled();
    // publishing is confirmed in the page; checked by a professional, the note that it is a template is left out
    await versions.first().getByRole("button", { name: "Publish" }).click();
    await admin.getByRole("alertdialog").getByLabel(/A professional has checked the notice/).check();
    await expectNoOverflow(admin, "the confirmation");
    await admin.getByRole("alertdialog").getByRole("button", { name: "Publish" }).click();
    await expect(versions.first().getByText("published", { exact: true })).toBeVisible();
    await expect(versions.first().getByRole("button", { name: "Publish" })).toHaveCount(0); // once only
    await expectNoOverflow(admin, "the versions");
    await admin.getByRole("button", { name: "German" }).click();
    await versions.first().getByRole("button", { name: "Show" }).click();
    await expect(admin.getByText(`Telefon: 01234 ${label}`).last()).toBeVisible();
    expect(await admin.getByText(`Telefon: 01234 ${label}`).count()).toBe(2); // the draft and the saved version
    // what visitors read, from the link beside the versions
    await expect(admin.getByRole("link", { name: "Open the published page" })).toHaveAttribute("href", "/terms/privacy");
    await admin.goto("/terms/privacy");
    await expect(admin.getByText(`A sentence of our own (${label}).`)).toBeVisible();
    await expect(admin.getByText("not legal advice")).toHaveCount(0);
    await expectNoOverflow(admin, "the published notice");
    // a third country without its basis leaves a placeholder: the version cannot be published
    await admin.goto("/admin/settings/privacy");
    await admin.getByLabel("The server is outside the EU/EEA").check();
    await expect(admin.getByLabel(/What transfers to third countries rest on/)).toBeVisible();
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    // in the draft: a version of the phone's run has the same line
    await expect(admin.getByRole("region", { name: "Draft" }).getByText(/^To fill in before publishing:/)).toBeVisible();
    await admin.getByRole("button", { name: "Save as version" }).click();
    await expect(versions).toHaveCount(before + 3);
    await expect(versions.first().getByRole("button", { name: "Publish" })).toBeDisabled();
    await expectNoOverflow(admin, "a version with a placeholder");
    // a saved version can be edited and saved as a new one
    await versions.first().getByRole("button", { name: "Edit" }).click();
    await box.fill((await box.inputValue()).replaceAll(/\[[^\]]+\]/g, "standard contractual clauses"));
    await admin.screenshot({ path: test.info().outputPath("privacy.png"), fullPage: true });
    await admin.getByRole("button", { name: "Back to the generated text" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Back to the generated text" }).click();
    await expect(box).toHaveCount(0);
    // more than the terms page takes is said before saving (the server finds out which: test_privacy, finding 16)
    await admin.route("**/privacy/draft", async (r) => {
      const res = await r.fetch();
      await r.fulfill({ response: res, json: { ...(await res.json()), too_long: ["de"] } });
    });
    await admin.reload();
    await expect(admin.getByText(/^\s*Too long to save/)).toBeVisible();
    await admin.unroute("**/privacy/draft");
    await api("PATCH", "/privacy/answers", { hosting_third_country: false });
    await api("POST", "/club/terms/remove", { doc: "privacy" });
    await api("PATCH", "/club/modules", { pettycash: false });
  });
}

// --- donations ---------------------------------------------------------------------------------------------------------

/** The donations module on, with the club's (made-up) tax data and a notice of last year. */
async function donationsSetup(api: Api): Promise<void> {
  await api("PATCH", "/club/modules", { donations: true, fees: true });
  await api("PATCH", "/donations/settings", { issuer_street: "Sportweg 1", issuer_postcode: "12345", issuer_city: "Musterstadt",
    tax_office: "Musterstadt", tax_number: "12/345/67890", notice_kind: "exemption", notice_date: daysAgo(400),
    notice_period: "2021 bis 2023", purposes: "des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)" });
}

test("donations: record a donation, issue a receipt, duplicate and cancel (desktop)", async ({ admin, api }) => {
  await donationsSetup(api);
  const stamp = Date.now();
  await api("POST", "/members", { first_name: "Greta", last_name: `Gebe${stamp}`, joined_on: "2020-01-01",
    street: "Lindenweg 3", postcode: "12345", city: "Musterstadt" });
  await admin.setViewportSize(DESKTOP);
  await admin.goto("/admin/donations");
  await expect(admin.getByText(/Receipts may be issued until/)).toBeVisible();
  await admin.getByRole("button", { name: "New donation" }).click();
  await admin.getByRole("combobox", { name: "Member" }).fill(`Gebe${stamp}`);
  await admin.getByRole("option", { name: new RegExp(`Gebe${stamp}`) }).click();
  await admin.getByLabel("Amount").fill("150");
  await admin.getByRole("button", { name: "Save" }).click();
  const row = admin.locator(".item", { hasText: `Greta Gebe${stamp}` }).last();
  await expect(row).toContainText("€150.00");
  // asked in the page first: a number is used up for good
  await row.getByRole("button", { name: "Issue receipt" }).click();
  await expect(row.getByRole("alertdialog")).toContainText(`Greta Gebe${stamp} for €150.00`);
  await row.getByRole("button", { name: "Cancel" }).click();
  const issuedTo = async () => (await api<{ items: { donor_name: string }[] }>("GET", "/donations/receipts")).items
    .filter((r) => r.donor_name === `Greta Gebe${stamp}`).length;
  expect(await issuedTo()).toBe(0);
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(row.getByRole("alertdialog")).toContainText("Delete the donation of");
  await row.getByRole("button", { name: "Cancel" }).click();
  await row.getByRole("button", { name: "Issue receipt" }).click();
  await row.getByRole("button", { name: "Issue now" }).click();
  await expect(admin.getByText(/Receipt \d{4}-\d{4} issued and stored/)).toBeVisible();
  expect(await issuedTo()).toBe(1);
  await admin.getByRole("link", { name: "To the receipts" }).click();
  const receipt = admin.locator(".item", { hasText: `Greta Gebe${stamp}` }).first();
  const copy = admin.waitForEvent("download");
  await receipt.getByRole("button", { name: "Club's copy (PDF)" }).click();
  expect((await copy).suggestedFilename()).toMatch(/^donation-receipt-\d{4}-\d{4}\.pdf$/);
  const dup = admin.waitForEvent("download");
  await receipt.getByRole("button", { name: "Duplicate for the donor" }).click();
  await receipt.getByRole("button", { name: "Yes, hand out" }).click();
  expect((await dup).suggestedFilename()).toMatch(/duplicate/);
  await expect(receipt).toContainText("1 duplicate,");
  await receipt.getByRole("button", { name: "Cancel receipt" }).click();
  await receipt.getByLabel("Reason").fill("meant for another receipt");
  await receipt.getByRole("button", { name: "Close" }).click();
  await receipt.getByRole("button", { name: "Cancel receipt" }).click();
  await expect(receipt.getByLabel("Reason")).toHaveValue("");
  await receipt.getByLabel("Reason").fill("wrong amount");
  await receipt.getByRole("button", { name: "Cancel receipt" }).click();
  await expect(receipt).toContainText("wrong amount");
  await expectNoOverflow(admin, "the receipts");
});

test("donations: a refused donation keeps its new donor, saving again does not add a second one", async ({ admin, api }) => {
  await donationsSetup(api);
  const name = `Neue Spenderin ${Date.now()}`;
  await admin.setViewportSize(DESKTOP);
  await admin.goto("/admin/donations");
  await admin.getByRole("button", { name: "New donation" }).click();
  await admin.getByLabel("New external donor").check();
  await admin.getByLabel("Name or company").fill(name);
  await admin.getByLabel("Kind").selectOption("expense");
  await admin.getByLabel("Amount").fill("30");
  await admin.getByLabel("Granted on").fill(daysAgo(300));
  await admin.getByLabel("Fell due on").fill(daysAgo(20));
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText(/Confirm that the claim was granted/)).toBeVisible(); // the confirmations are missing
  for (const box of [/in earnest/, /could have paid/]) await admin.getByRole("checkbox", { name: box }).check();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.locator(".item", { hasText: name }).last()).toContainText("€30.00");
  const donors = await api<{ items: { name: string }[] }>("GET", "/donations/donors");
  expect(donors.items.filter((d) => d.name === name)).toHaveLength(1);
});

test("donations: settings keep what is typed when the signature goes, the § 60a wording, one day left, a donor removed", async ({ admin, api }) => {
  await donationsSetup(api);
  await api("PATCH", "/donations/settings", { machine: true, machine_notified_on: daysAgo(9), facsimile: { strokes: [[[0.1, 0.5], [0.9, 0.4]]] } });
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/donations/settings");
  await admin.getByLabel("Tax number").fill("99/999/99999");
  await admin.getByRole("button", { name: "Remove signature" }).click();
  await admin.getByRole("button", { name: "Yes, remove" }).click();
  await expect(admin.getByText("No signature stored.")).toBeVisible();
  await expect(admin.getByLabel("Tax number")).toHaveValue("99/999/99999");
  await expect(admin.getByLabel("Make receipts for money donations by machine")).not.toBeChecked();
  await admin.getByLabel("Tax office told on").fill(""); // can be emptied
  await expect(admin.getByLabel("Purposes promoted in the sentence")).toHaveCount(0);
  await admin.getByLabel("Latest notice").selectOption("60a");
  await admin.getByLabel("Purposes promoted in the sentence").fill("den Sport");
  await expectNoOverflow(admin, "the settings with a § 60a notice (phone)");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText("Saved", { exact: false })).toBeVisible();
  expect(await api("GET", "/donations/settings")).toMatchObject({ tax_number: "99/999/99999", machine_notified_on: null, purposes_60a: "den Sport" });
  await admin.route("**/api/v1/donations/settings", async (r) => {
    const response = await r.fetch();
    await r.fulfill({ response, json: { ...(await response.json()), warn: true, days_left: 1 } });
  });
  await admin.goto("/admin/donations");
  await expect(admin.getByText("(1 day left)")).toBeVisible();
  // a donor without donations goes only after a question
  const name = `Weg ${Date.now()}`;
  await api("POST", "/donations/donors", { name });
  await admin.goto("/admin/donations/donors");
  await admin.getByRole("button", { name }).click();
  await admin.getByRole("button", { name: "Remove donor" }).click();
  await expect(admin.getByRole("alertdialog")).toContainText(`Remove the donor ${name}?`);
  await admin.getByRole("button", { name: "Yes, remove" }).click();
  await expect(admin.getByRole("button", { name })).toHaveCount(0);
});

test("donations at 390 px: every tab, long names, a collective receipt and a bank row booked as donation", async ({ admin, api }) => {
  await donationsSetup(api);
  const stamp = Date.now();
  const year = new Date().getFullYear();
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Sammel", last_name: `Spender${LONG}${stamp}`,
    joined_on: "2020-01-01", street: "Lange Straße 1", postcode: "12345", city: "Musterstadt" });
  for (const amount of [1000, 2500]) await api("POST", "/donations", { member_id: m.id, kind: "money", way: "cash", amount, received_on: daysAgo(1) });
  await api("POST", "/donations/donors", { name: `Autohaus ${LONG}`, street: "Ring 7", postcode: "12345", city: "Musterstadt" });
  await admin.setViewportSize(PHONE);
  for (const tab of ["donations", "receipts", "donors", "settings"]) {
    await admin.goto(`/admin/donations/${tab}`);
    await expect(admin.locator("main h1").first()).toBeVisible();
    await expectNoOverflow(admin, `/admin/donations/${tab}`);
  }
  // only donations in kind open: their value, no "€0.00" and no count of money
  const goods = await api<{ id: number }>("POST", "/donations/donors", { name: `Sachspender ${stamp}`, street: "Ring 7", postcode: "12345", city: "Musterstadt" });
  await api("POST", "/donations", { donor_id: goods.id, kind: "in_kind", origin: "private", description: "Tor, neu", amount: 45000, received_on: daysAgo(1) });
  await admin.goto("/admin/donations");
  const inKind = admin.locator("section .row", { hasText: `Sachspender ${stamp}` }).first(); // the list of donations follows
  await expect(inKind).toContainText("1 in kind (€450.00)");
  await expect(inKind).not.toContainText(/€0\.00|money donation/);
  const open = admin.locator("section .row", { hasText: `Spender${LONG}${stamp}` }).first();
  await expect(open).toContainText("€35.00");
  await open.getByRole("button", { name: "Collective receipt" }).click();
  await expectNoOverflow(admin, "the question before a collective receipt (phone)");
  await open.getByRole("button", { name: "Issue now" }).click();
  await expect(admin.getByText(/issued and stored/)).toBeVisible();
  await expect(admin.locator(".item", { hasText: `Spender${LONG}${stamp}` }).first()).toContainText(/Receipt \d{4}-\d{4}/);
  await expectNoOverflow(admin, "donations with a collective receipt (phone)");
  await admin.goto("/admin/donations/receipts");
  await expect(admin.locator(".item", { hasText: "Collective receipt" }).first()).toContainText(String(year));
  await expectNoOverflow(admin, "receipts with long names (phone)");
  // a transfer on the bank statement that is no fee payment becomes a donation
  await admin.goto("/admin/fees/import");
  await admin.getByLabel("File").setInputFiles({ name: "spende.xml", mimeType: "application/xml",
    buffer: Buffer.from(camt("75.00", `DON${stamp}`, "Paula Gönner", `Spende${"Hallenboden".repeat(6)}`)) });
  await admin.getByRole("button", { name: "Read" }).click();
  await expect(admin.getByRole("link", { name: "Book as donation" }).last()).toBeVisible();
  await expectNoOverflow(admin, "a statement with a long word as remittance (phone)");
  await admin.getByRole("link", { name: "Book as donation" }).last().click();
  await expect(admin.getByText(/From the bank statement:/)).toBeVisible();
  await admin.getByLabel("New external donor").check();
  await expect(admin.getByLabel("Name or company")).toHaveValue("Paula Gönner");
  await expectNoOverflow(admin, "a donation from a bank row (phone)");
  // a slow server: the form's own address ends in "back=/admin/fees/import", so only the path tells that it was left
  await admin.route("**/api/v1/donations", async (r) => {
    if (r.request().method() === "POST") await new Promise((done) => setTimeout(done, 1000));
    await r.continue();
  });
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin).toHaveURL((url) => url.pathname === "/admin/fees/import");
  const donations = await api<{ items: { donor_name: string; amount: number; from_bank: boolean }[] }>("GET", `/donations?year=${year}`);
  expect(donations.items.find((d) => d.donor_name === "Paula Gönner")).toMatchObject({ amount: 7500, from_bank: true });
  // the next transfer from her suggests her by name, as a guess to be checked
  await admin.getByLabel("File").setInputFiles({ name: "spende2.xml", mimeType: "application/xml",
    buffer: Buffer.from(camt("20.00", `DON2${stamp}`, "Gönner, Paula", "Spende Tornetze")) });
  await admin.getByRole("button", { name: "Read" }).click();
  await admin.locator("tr", { hasText: "Spende Tornetze" }).getByRole("link", { name: "Book as donation" }).click();
  await expect(admin.getByText("Suggested by the sender's name: Paula Gönner. Please check.")).toBeVisible();
  await expect(admin.getByLabel("Known donor").first()).toBeChecked();
});

// --- assemblies --------------------------------------------------------------------------------------------------------

/** A committee whose members are the holders of its offices (only this test's people are entitled): Ina speaks for it,
 * Ina, Ole and Pia are its members. Names are long on purpose. */
async function committee(api: Api, label: string, extra: Record<string, unknown> = {}) {
  await api("PATCH", "/club/modules", { assembly: true });
  const stamp = `${label}-${Date.now()}`;
  const last = `Gremium-Schwarzenberg-Lüdenscheidt-${stamp}`;
  const body = await api<{ id: number }>("POST", "/assembly/bodies", { name: `Committee ${stamp}`, kind: "committee", voters: "offices",
    proxies: true, proxy_limit: 1, quorum_kind: "count", quorum_value: 2, invite_forms: ["post"], ...extra });
  const office = (name: string, kind: string, seats: number) => api<{ id: number }>("POST", "/assembly/offices", { body_id: body.id, name, kind, seats });
  const member = await office("Member", "member", 3);
  const speaker = await office("Speaker", "chair", 1);
  const people: Record<string, number> = {};
  for (const first of ["Ina", "Ole", "Pia"]) {
    const m = await api<{ id: number }>("POST", "/members", { first_name: first, last_name: last, birth_date: "1980-01-01", joined_on: "2020-01-01",
      street: "Hauptstr. 1", postcode: "12345", city: "Musterstadt" });
    people[first] = m.id;
    await api("POST", "/assembly/terms", { office_id: member.id, member_id: m.id, start_on: "2024-01-01" });
  }
  await api("POST", "/assembly/terms", { office_id: speaker.id, member_id: people.Ina, start_on: "2024-01-01" });
  return { stamp, last, body: body.id, speaker: speaker.id, people };
}

/** A click that saves a PDF: its name, after a look at its first bytes. */
async function savedPdf(page: Page, click: () => Promise<void>): Promise<string> {
  const download = page.waitForEvent("download");
  await click();
  const file = await download;
  expect(readFileSync(await file.path()).subarray(0, 5).toString()).toBe("%PDF-");
  return file.suggestedFilename();
}

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`assemblies: check-in with a proxy, a vote, signed minutes (${label})`, async ({ admin, api }) => {
    const { stamp, last, body } = await committee(api, label);
    const meeting = await api<{ id: number }>("POST", "/assembly/meetings", { body_id: body, title: `Sitting ${stamp}`, day: daysAgo(0),
      start_time: "18:00", place: "Club room" });
    await api("POST", "/assembly/items", { meeting_id: meeting.id, title: "New balls", kind: "resolution" });
    await admin.setViewportSize(size);
    await admin.goto(`/admin/assembly?meeting=${meeting.id}`);
    await admin.getByRole("button", { name: "Open the meeting" }).click();
    await admin.getByRole("button", { name: "Check-in", exact: true }).click();
    await expectNoOverflow(admin, "the check-in list");
    // by the name in bold: a proxy's row names its holder too
    const row = (first: string) => admin.locator("ul.people > li").filter({ has: admin.locator("strong", { hasText: `${first} ${last}` }) });
    await row("Ina").getByRole("button", { name: "Here" }).click();
    await expect(row("Ina")).toHaveClass(/present/);
    // one of two needed: the votes page says so and records only after asking once more
    await admin.getByRole("button", { name: "Votes", exact: true }).click();
    await expect(admin.getByText("No quorum: 2 votes are needed.")).toBeVisible();
    await admin.getByLabel("Yes").fill("1");
    await admin.getByRole("button", { name: "Record" }).click();
    await expect(admin.getByRole("button", { name: "Record anyway" })).toBeVisible();
    await expect(admin.locator(".outcome")).toHaveCount(0);
    await expectNoOverflow(admin, "a vote without a quorum");
    await admin.getByRole("button", { name: "Check-in", exact: true }).click();
    await row("Ole").getByRole("button", { name: "Proxy" }).click();
    await row("Ole").getByLabel(/Proxy to a member/).selectOption({ label: `Ina ${last}` });
    // a tap answers with the counts: the meeting is not read again for it
    const whole = new RegExp(`/assembly/meetings/${meeting.id}$`);
    const read: string[] = [];
    admin.on("request", (r) => void (whole.test(r.url()) && read.push(r.url())));
    await row("Ole").getByRole("button", { name: "Save" }).click();
    await expect(row("Ina")).toContainText("carries 1");
    await expect(admin.getByText("needed: quorum reached")).toBeVisible();
    await expectNoOverflow(admin, "the check-in list with a proxy");
    await admin.getByLabel("Guest").fill("Press");
    await admin.getByRole("button", { name: "Add", exact: true }).click();
    await expect(admin.getByText("Press")).toBeVisible();
    expect(read).toEqual([]);
    // a slow server: the meeting as read when the votes are opened arrives only when the vote is recorded; it must
    // not undo it
    let record!: () => void;
    const recorded = new Promise<void>((done) => (record = done));
    let late: Promise<void> | undefined;
    await admin.route(whole, async (route) => {
      const answer = await route.fetch();
      late = recorded.then(() => route.fulfill({ response: answer }));
      await late;
    });
    const asked = admin.waitForRequest(whole);
    await admin.getByRole("button", { name: "Votes", exact: true }).click();
    await asked;
    // more votes than present are refused, then the right count
    await admin.getByLabel("Yes").fill("3");
    await admin.getByRole("button", { name: "Record" }).click();
    await expect(admin.getByText("3 votes, but only 2 present.")).toBeVisible();
    await admin.getByLabel("Yes").fill("2");
    await admin.getByRole("button", { name: "Record" }).click();
    await expect(admin.locator(".outcome")).toContainText("adopted");
    const arrived = admin.waitForResponse(whole);
    record();
    await arrived;
    await late;
    await admin.evaluate(() => new Promise((done) => setTimeout(done, 100))); // the page has taken it (or dropped it)
    await expect(admin.locator(".outcome")).toContainText("adopted");
    await admin.unrouteAll({ behavior: "wait" });
    await expectNoOverflow(admin, "votes");
    await admin.getByRole("button", { name: "Minutes", exact: true }).click();
    await admin.getByLabel("Chair").fill(`Ina ${last}`);
    await admin.getByLabel("Minute taker").fill(`Pia ${last}`);
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    await admin.getByRole("button", { name: "Close the meeting" }).click();
    for (const role of ["Chair", "Minute taker"]) {
      await admin.locator("ul.plain li").filter({ hasText: `${role}:` }).getByRole("button", { name: "Sign" }).click();
      await sign(admin);
      await expectNoOverflow(admin, "signing the minutes");
      await admin.locator("form.inline-box").getByRole("button", { name: "Sign", exact: true }).click();
      await expect(admin.locator("ul.plain li").filter({ hasText: `${role}:` })).toContainText("signed on screen");
    }
    await expect(admin.getByText("Signed by both")).toBeVisible();
    await expect(admin.getByLabel("Chair")).toBeDisabled();
    expect(await savedPdf(admin, () => admin.getByRole("button", { name: "Signed minutes (PDF)" }).click())).toMatch(/^Minutes-\d{4}-\d{2}-\d{2}\.pdf$/);
    await expectNoOverflow(admin, "signed minutes");
  });

  test(`assemblies: an election with a second ballot, text kept, a signature taken back (${label})`, async ({ admin, api }) => {
    const { stamp, last, body, speaker, people } = await committee(api, `w${label}`);
    const meeting = await api<{ id: number }>("POST", "/assembly/meetings", { body_id: body, title: `Election ${stamp}`, day: daysAgo(0),
      start_time: "18:00", place: "Club room" });
    await api("POST", "/assembly/items", { meeting_id: meeting.id, title: "Statutes", kind: "statute", majority: "three_quarters", secret: true });
    await api("POST", "/assembly/items", { meeting_id: meeting.id, title: "New speaker", kind: "election", office_id: speaker });
    await api("POST", `/assembly/meetings/${meeting.id}/open`, {});
    for (const id of Object.values(people)) await api("POST", `/assembly/meetings/${meeting.id}/checkin`, { member_id: id, state: "present" });
    await admin.setViewportSize(size);
    await admin.goto(`/admin/assembly?meeting=${meeting.id}&part=votes`);
    const card = (title: string) => admin.locator("article").filter({ has: admin.getByRole("heading", { name: title }) });
    const election = card("New speaker");
    // counted for the statutes and not recorded yet: work on the election keeps it
    await card("Statutes").getByLabel("Yes").fill("2");
    await card("Statutes").getByLabel("No", { exact: true }).fill("1");
    await election.getByLabel("Add a candidate (member)").fill(last);
    await election.getByRole("option", { name: "Ole" }).click();
    await expect(election.locator("li.cand")).toHaveCount(1);
    await election.getByLabel("Or a name").fill("Nora Neu");
    await election.getByRole("button", { name: "Add" }).click();
    await expect(election.locator("li.cand")).toHaveCount(2);
    await expect(election.getByLabel("Or a name")).toHaveValue("");
    await expectNoOverflow(admin, "the candidates");
    const votes = async (ole: string, nora: string, abstain: string) => {
      await election.getByLabel(`Votes for Ole ${last}`).fill(ole);
      await election.getByLabel("Votes for Nora Neu").fill(nora);
      await election.getByLabel("Abstentions").fill(abstain);
    };
    await votes("1", "1", "1");
    await election.getByRole("button", { name: "Record" }).click();
    await expect(election.locator(".outcome")).toContainText("tie: a further ballot");
    await election.getByLabel(/A further ballot/).check();
    await votes("2", "1", "");
    await election.getByRole("button", { name: "Record" }).click();
    await expect(election.locator(".outcome")).toContainText("elected");
    await expect(election).toContainText("Ballot 1:");
    await expect(card("Statutes").getByLabel("Yes")).toHaveValue("2");
    await card("Statutes").getByRole("button", { name: "Record" }).click();
    await expect(card("Statutes").locator(".outcome")).toContainText("rejected"); // two thirds, three quarters needed
    // applied after the acceptance and a preview: Ina's term ends, Ole follows
    await election.getByRole("button", { name: /Apply to the office/ }).click();
    await expect(admin.getByText("Each one elected must accept first.")).toBeVisible();
    await election.getByLabel("accepts").check();
    await election.getByRole("button", { name: /Apply to the office/ }).click();
    await expect(election).toContainText(`These terms end the day before: Ina ${last}`);
    await expectNoOverflow(admin, "applying an election");
    await election.getByRole("button", { name: "Apply", exact: true }).click();
    await expect(election.getByText("Applied to the office.")).toBeVisible();
    // notes typed and not saved stay when another part is opened and when the meeting is closed
    await admin.getByRole("button", { name: "Minutes", exact: true }).click();
    await admin.getByLabel("Notes").first().fill("A long talk.");
    await admin.getByRole("button", { name: "Votes", exact: true }).click();
    await admin.getByRole("button", { name: "Minutes", exact: true }).click();
    await admin.getByRole("button", { name: "Close the meeting" }).click();
    await expect(admin.getByLabel("Notes").first()).toHaveValue("A long talk.");
    await expect(admin.getByText("Save the minutes before they are signed.")).toBeVisible();
    const line = (role: string) => admin.locator("ul.plain li").filter({ hasText: `${role}:` });
    await expect(line("Chair").getByRole("button", { name: "Sign" })).toBeDisabled();
    await admin.getByRole("button", { name: "Save" }).click();
    expect(await savedPdf(admin, () => admin.getByRole("button", { name: "Draft (PDF)" }).click())).toMatch(/^Minutes-draft-/);
    // signed with a typed name; a change of the votes afterwards takes the signature back
    const typeSignature = async (role: string, name: string) => {
      await line(role).getByRole("button", { name: "Sign" }).click();
      const form = admin.locator("form.inline-box");
      await form.getByLabel("Name", { exact: true }).fill(name);
      await form.getByRole("button", { name: /Type your name/ }).click();
      await form.getByLabel(/typed as signature/).fill(name);
      await form.getByLabel(/I confirm/).check();
      await expectNoOverflow(admin, "a typed signature");
      await form.getByRole("button", { name: "Sign", exact: true }).click();
    };
    await typeSignature("Chair", `Ina ${last}`);
    await expect(line("Chair")).toContainText("typed");
    await admin.getByRole("button", { name: "Votes", exact: true }).click();
    await card("Statutes").getByLabel("Yes").fill("3");
    await card("Statutes").getByLabel("No", { exact: true }).fill("0");
    await card("Statutes").getByRole("button", { name: "Record" }).click();
    await expect(card("Statutes").locator(".outcome")).toContainText("adopted");
    await admin.getByRole("button", { name: "Minutes", exact: true }).click();
    await expect(line("Chair")).toContainText("not signed");
    await typeSignature("Chair", `Ina ${last}`);
    await typeSignature("Minute taker", `Pia ${last}`);
    await expect(admin.getByText("Signed by both")).toBeVisible();
    // the new holder with the meeting that elected him
    await admin.goto("/admin/assembly/bodies");
    await expect(admin.locator("ul.offices > li").filter({ hasText: `elected at Election ${stamp}` })).toContainText(`Ole ${last}`);
    await expectNoOverflow(admin, "bodies and offices");
  });

  test(`assemblies: agenda, motion and letters, opening early asks once more (${label})`, async ({ admin, api }) => {
    const { stamp, last } = await committee(api, `p${label}`);
    await admin.setViewportSize(size);
    await admin.goto("/admin/assembly");
    await admin.getByRole("button", { name: "New meeting" }).click();
    await admin.getByLabel("Body").selectOption({ label: `Committee ${stamp}` });
    await admin.getByLabel("Title").fill(`Prepared ${stamp}`);
    await admin.getByLabel("Day").fill(daysAgo(-40));
    await admin.getByLabel("Place").fill("Club room");
    await expectNoOverflow(admin, "a new meeting");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("heading", { name: `Prepared ${stamp}` })).toBeVisible();
    for (const title of ["Report", "Election of the speaker"]) {
      await admin.getByRole("button", { name: "Add an item" }).click();
      await admin.getByLabel("Item", { exact: true }).fill(title);
      if (title !== "Report") {
        await admin.getByLabel("Kind").selectOption({ label: "Election" });
        await admin.getByLabel("Office").selectOption({ label: `Committee ${stamp}: Speaker` });
      }
      await admin.getByRole("button", { name: "Save" }).click();
      await expect(admin.locator("ol.agenda > li").last()).toContainText(title);
    }
    await admin.locator("ol.agenda > li").last().getByRole("button", { name: "Move up" }).click();
    await expect(admin.locator("ol.agenda > li").first()).toContainText("Election of the speaker");
    await admin.getByRole("button", { name: "Record a motion" }).click();
    await admin.getByLabel("Made by (member)").fill(last);
    await admin.getByRole("option", { name: "Pia" }).click();
    await admin.getByLabel("Motion", { exact: true }).fill("Two small goals");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Two small goals")).toBeVisible();
    // a red button asks first, in the page
    const report = admin.locator("ol.agenda > li").last();
    await report.getByRole("button", { name: "Remove" }).click();
    await expect(report.getByText("Remove “Report” from the agenda?")).toBeVisible();
    await expectNoOverflow(admin, "asking before an item goes");
    await report.getByRole("button", { name: "Cancel" }).click();
    await expect(admin.locator("ol.agenda > li")).toHaveCount(2);
    await expectNoOverflow(admin, "the preparation");
    await expect(admin.getByText("3 entitled to vote: 0 invitations by e-mail, 3 letters to print.")).toBeVisible();
    await admin.getByRole("button", { name: "Invite now" }).click();
    await expect(admin.getByText("Invited: 0 e-mails, 3 letters.")).toBeVisible();
    await savedPdf(admin, () => admin.getByRole("button", { name: "Letters to print (PDF): 3" }).click());
    await expect(admin.getByText("3 of 3 printed")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Letters to print" })).toHaveCount(0); // only new ones; all again on request
    await savedPdf(admin, () => admin.getByRole("button", { name: "All letters again" }).click());
    await admin.getByRole("button", { name: "Open the meeting" }).click();
    await expect(admin.getByText(/nobody can be invited any more/)).toBeVisible();
    await expectNoOverflow(admin, "opening early");
    await admin.getByRole("button", { name: "Open anyway" }).click();
    await expect(admin.getByRole("button", { name: "Close the meeting" })).toBeVisible();
  });

  test(`assemblies: a cancelled meeting's letters, holders corrected, the state's holidays (${label})`, async ({ admin, api }) => {
    const { stamp, last, body } = await committee(api, `c${label}`);
    const meeting = await api<{ id: number }>("POST", "/assembly/meetings", { body_id: body, title: `Spare ${stamp}`, day: daysAgo(-40), start_time: "18:00" });
    await api("POST", `/assembly/meetings/${meeting.id}/invite`, {});
    await admin.setViewportSize(size);
    await admin.goto(`/admin/assembly?meeting=${meeting.id}`);
    await savedPdf(admin, () => admin.getByRole("button", { name: "Letters to print (PDF): 3" }).click());
    await admin.getByRole("button", { name: "Cancel the meeting" }).click();
    await admin.getByLabel("Reason").fill("Burst pipe");
    await admin.locator("form").getByRole("button", { name: "Cancel the meeting" }).click();
    await expect(admin.getByText("Tell them that it does not take place.")).toBeVisible();
    await expectNoOverflow(admin, "a cancelled meeting");
    expect(await savedPdf(admin, () => admin.getByRole("button", { name: "Letters that say so (PDF): 3" }).click())).toMatch(/^Cancellations-by-post-/);
    // a holder's term: ended by mistake and taken back, then removed after asking
    await admin.goto("/admin/assembly/bodies");
    const card = admin.locator("section.card").filter({ has: admin.getByRole("heading", { name: `Committee ${stamp}` }) });
    const office = card.locator("ul.offices > li").filter({ has: admin.locator("strong", { hasText: "Speaker" }) });
    const holder = office.locator("ul.plain:not(.hist) > li").filter({ hasText: `Ina ${last}` });
    await office.getByRole("button", { name: "History" }).click();
    await expect(holder.getByRole("button")).toHaveCount(0); // what changes a term comes with "Edit"
    await office.getByRole("button", { name: "Edit" }).click();
    await holder.getByRole("button", { name: "End the term" }).click();
    await office.getByLabel("Last day").fill(daysAgo(1));
    await office.locator("form").getByRole("button", { name: "End the term" }).click();
    await expect(holder).toHaveCount(0);
    await office.getByRole("button", { name: "Take the end back" }).click();
    await expect(holder).toHaveCount(1);
    await holder.getByRole("button", { name: "Correct" }).click();
    await office.getByLabel("From").fill("2025-02-01");
    await expectNoOverflow(admin, "correcting a holder");
    await office.getByRole("button", { name: "Save" }).click();
    await expect(holder).toContainText("02/01/2025");
    await holder.getByRole("button", { name: "Remove" }).click();
    await expect(holder.getByText(/as entered by mistake/)).toBeVisible();
    await expectNoOverflow(admin, "removing a holder");
    await holder.getByRole("button", { name: "Remove" }).click();
    await expect(office).toContainText("1 vacant");
    await admin.goto("/admin/assembly/settings");
    await admin.getByLabel("Holidays of the state, every year").selectOption({ label: "Nordrhein-Westfalen" });
    await admin.getByRole("button", { name: "Add a day" }).click();
    await admin.getByLabel("Own day 1").fill("2027-02-08");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    await expectNoOverflow(admin, "the assemblies' settings");
    await api("PATCH", "/assembly/settings", { state: "", extra_holidays: [] });
  });
}

// --- halls and inventory -----------------------------------------------------------------------------------------------

/** A day after today, as ISO date. Today is the club's (Europe/Berlin), which near midnight is not the machine's. */
function daysAhead(days: number): string {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(new Date());
  return new Date(Date.parse(`${today}T12:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10);
}

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`halls: a booking with a conflict of thirds, the week, a key handed out with a signature, an item lent (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { facilities: true });
    const stamp = Date.now();
    const hall = await api<{ id: number }>("POST", "/facilities", { name: `Halle ${label} ${stamp}`, kind: "hall" });
    const third = await api<{ id: number }>("POST", "/facilities", { name: "Drittel A", kind: "part", parent_id: hall.id });
    await api("POST", "/facilities", { name: "Drittel B", kind: "part", parent_id: hall.id });
    const day = daysAhead(9);
    await api("POST", "/facilities/bookings", { facility_id: third.id, title: `Punktspiel ${stamp}`, kind: "match", first_day: day,
      start_time: "18:00", end_time: "20:00" });
    await api("POST", "/members", { first_name: "Hanna", last_name: `Hallenwart${stamp}`, joined_on: "2020-01-01" });
    await api("POST", "/facilities/keys", { number: `K-${label}-${stamp}`, doors: "Haupteingang", deposit: 2000 });
    await api("POST", "/facilities/items", { name: `Bälle ${label} ${stamp}`, stock: true, quantity: 10 });
    await api("POST", "/groups", { name: `Ballgruppe ${label} ${stamp}` });
    await admin.setViewportSize(size);
    // a booking of the whole hall at the same time is refused, then saved on purpose
    await admin.goto("/admin/facilities/bookings");
    await admin.getByRole("button", { name: "New booking" }).click();
    await admin.locator("form").getByRole("combobox", { name: /^Facility/ }).selectOption({ label: `Halle ${label} ${stamp}` });
    await admin.getByLabel("Title", { exact: true }).fill(`Sportfest ${stamp}`);
    await admin.getByLabel("First day", { exact: true }).fill(day);
    await admin.getByLabel("From", { exact: true }).fill("19:00");
    await admin.getByLabel("To", { exact: true }).fill("21:00");
    await expectNoOverflow(admin, "the booking form");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("alert")).toContainText("Something is in the way");
    await expect(admin.getByText(`Punktspiel ${stamp}`).first()).toBeVisible();
    await admin.getByLabel(/Save anyway/).check();
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText(`Sportfest ${stamp}`).first()).toBeVisible();
    // the week of the hall with both, marked as a conflict
    await admin.goto("/admin/facilities");
    await admin.getByRole("combobox", { name: /^Facility/ }).selectOption({ label: `Halle ${label} ${stamp}` });
    // the booking day lies in the next week or the one after (Monday weeks)
    const weekday = (new Date(`${daysAhead(0)}T12:00:00Z`).getUTCDay() + 6) % 7;
    for (let i = 0; i < Math.floor((weekday + 9) / 7); i++) await admin.getByRole("button", { name: "Later" }).click();
    await expect(admin.getByText(`Sportfest ${stamp}`)).toBeVisible();
    await expect(admin.locator(".state.warn", { hasText: "conflict" }).first()).toBeVisible();
    await expectNoOverflow(admin, "the week of a hall");
    await admin.getByRole("button", { name: "Month" }).click();
    await expectNoOverflow(admin, "the month of a hall");
    const cell = admin.locator(".cell").first();
    const [box, number] = [await cell.boundingBox(), await cell.locator(".no").boundingBox()];
    expect(number!.x - box!.x, "the day's number stands at the left edge").toBeLessThan(12);
    // the open tab is in sight on a phone too, and nothing claims to be saved before anything was
    await admin.goto("/admin/facilities/settings");
    await expect(admin.getByLabel(/^Lending days/)).toBeVisible();
    await expect(admin.getByRole("link", { name: "Settings", exact: true }).and(admin.locator(".active"))).toBeInViewport({ ratio: 0.9 });
    await expect(admin.getByText("Saved.")).toHaveCount(0);
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    // a key handed out with a signature on the screen
    await admin.goto("/admin/facilities/keys");
    const keyRow = admin.locator(".row", { hasText: `K-${label}-${stamp}` });
    await keyRow.getByRole("button", { name: "Hand out" }).click();
    await admin.getByLabel("To a member", { exact: true }).fill(`Hallenwart${stamp}`);
    await admin.getByRole("option", { name: new RegExp(`Hallenwart${stamp}`) }).click();
    await sign(admin);
    await expectNoOverflow(admin, "handing out a key");
    await admin.locator("form").getByRole("button", { name: "Hand out" }).click();
    await expect(keyRow).toContainText(`Hanna Hallenwart${stamp}`);
    await expect(keyRow).toContainText("issued");
    // an item lent to a group
    await admin.goto("/admin/facilities/inventory");
    const itemRow = admin.locator(".row", { hasText: `Bälle ${label} ${stamp}` });
    await itemRow.getByRole("button", { name: "Lend" }).click();
    await admin.getByRole("combobox", { name: /^… or to a group/ }).selectOption({ label: `Ballgruppe ${label} ${stamp}` });
    await admin.getByLabel("Quantity", { exact: true }).fill("4");
    await admin.locator("form").getByRole("button", { name: "Lend" }).click();
    await expect(itemRow).toContainText("6 of 10 available");
    await expectNoOverflow(admin, "the inventory");
  });
}

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`halls: what is there can be changed, saved and removed in the page, red buttons ask first (${label})`, async ({ admin, api }) => {
    test.setTimeout(60_000);
    await api("PATCH", "/club/modules", { facilities: true });
    const stamp = `${label} ${Date.now()}`;
    const hall = await api<{ id: number }>("POST", "/facilities", { name: `Halle ${stamp}`, kind: "hall",
      hours: { "0": [["08:00", "12:00"], ["14:00", "24:00"]] } });
    const day = daysAhead(9);
    const booking = await api<{ id: number }>("POST", "/facilities/bookings", { facility_id: hall.id, title: `Turnier ${stamp}`,
      first_day: day, start_time: "18:00", end_time: "20:00", allow_conflicts: true });
    const member = await api<{ id: number }>("POST", "/members", { first_name: "Karla", last_name: `Karte${Date.now()}`, joined_on: "2020-01-01" });
    const item = await api<{ id: number }>("POST", "/facilities/items", { name: `Pumpe ${stamp}`, value: 1250 });
    await api("POST", "/facilities/lendings", { item_id: item.id, member_id: member.id });
    await api("POST", "/facilities/keys", { number: `S-${stamp}`, deposit: 2000 });
    await api("PATCH", "/facilities/settings", { key_deposit: 2000 });
    await admin.setViewportSize(size);

    // a booking: its title changes, everything else stays; cancelling asks first
    await admin.goto("/admin/facilities/bookings");
    const booked = admin.locator(".row", { hasText: `Turnier ${stamp}` });
    await booked.getByRole("button", { name: "Edit" }).click();
    await admin.getByLabel("Title", { exact: true }).fill(`Pokal zum Turnier ${stamp}`);
    await admin.getByLabel("From", { exact: true }).fill("17:30");
    await admin.getByLabel("To", { exact: true }).fill("19:30");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("alert")).toContainText("Something is in the way"); // outside the opening hours
    await admin.getByLabel(/Save anyway/).check();
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(booked).toContainText(`Pokal zum Turnier ${stamp}`);
    await expect(booked).toContainText("17:30–19:30");
    await expect(admin.getByRole("alert")).toHaveCount(0);
    await booked.getByRole("button", { name: "Cancel booking" }).click();
    await expect(booked).toContainText("The facility is free again");
    await expectNoOverflow(admin, "the question before a booking is cancelled");
    const stored = async () => (await api<{ items: { id: number; status: string }[] }>("GET", "/facilities/bookings")).items.find((b) => b.id === booking.id)?.status;
    expect(await stored(), "one click cancels nothing").toBe("approved");
    await booked.getByRole("button", { name: "Cancel booking" }).click();
    await expect(booked).toContainText("cancelled");

    // the facility: address and hours; the second window of a day stays; taken out of use
    await admin.goto("/admin/facilities/facilities");
    // by its heading: other tests' trainings may name the hall in the list below it
    const card = admin.locator("section.card").filter({ has: admin.getByRole("heading", { name: `Halle ${stamp}` }) });
    await card.getByRole("button", { name: "Edit" }).first().click();
    await admin.getByLabel("Address", { exact: true }).fill("Neue Straße 5");
    await admin.getByLabel("Tue", { exact: true }).check();
    await expect(admin.getByLabel("Mon From")).toHaveCount(2);
    await expectNoOverflow(admin, "the opening hours");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(card).toContainText("Neue Straße 5");
    await expect(card).toContainText("Mon 08:00–12:00, 14:00–24:00 · Tue 08:00–22:00 · Wed Closed");
    await card.getByRole("button", { name: "Edit" }).first().click();
    await admin.getByLabel("In use", { exact: true }).uncheck();
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(card).toContainText("not in use");
    // the calendar link leads to the public address, not to the administration's port
    await card.getByRole("button", { name: "Calendar link" }).click();
    await expect(card.locator("code")).toHaveText(new RegExp(`^http://${new URL(admin.url()).hostname}/api/v1/public/facilities/feeds/`));

    // an item: its place; an amount that is none is not dropped without a word; not given back it is lost
    await admin.goto("/admin/facilities/inventory");
    const pump = admin.locator(".row", { hasText: `Pumpe ${stamp}` });
    await pump.getByRole("button", { name: "Edit" }).click();
    await admin.getByLabel(/^Location/).fill("Regal 7");
    await admin.getByLabel(/^Value per piece/).fill("abc");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByRole("alert")).toContainText("Please enter an amount");
    await expect(pump).toContainText("€12.50");
    await admin.getByLabel(/^Value per piece/).fill("13");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(pump).toContainText("Regal 7");
    await expect(pump).toContainText("€13.00");
    await pump.getByRole("button", { name: "Details" }).click();
    const detail = admin.locator("section.card.stack", { hasText: `Pumpe ${stamp}` });
    await detail.getByRole("button", { name: "Take back" }).click();
    await admin.getByLabel(/Not given back/).check();
    await admin.locator("form").getByRole("button", { name: "Take back" }).click();
    await expect(detail).toContainText("lost");
    await admin.getByLabel(/Also lost/).check();
    await pump.last().getByRole("button", { name: "Edit" }).click();
    await admin.getByRole("button", { name: "Delete item" }).click();
    await expectNoOverflow(admin, "the question before an item is deleted");
    await admin.getByRole("button", { name: "Delete item" }).click();
    await expect(admin.getByText(`Pumpe ${stamp}`)).toHaveCount(0);

    // a key: a new one starts with the usual deposit; an emptied deposit is none; nobody holds it: it can go
    // a slow answer: the new key's form waits for the usual deposit instead of starting empty
    await admin.route("**/api/v1/facilities/keys", async (route) => {
      await new Promise((done) => setTimeout(done, 800));
      await route.continue();
    }, { times: 1 });
    await admin.goto("/admin/facilities/keys");
    await admin.getByRole("button", { name: "New key" }).click();
    await expect(admin.getByLabel(/^Deposit/)).toHaveValue("20.00");
    await admin.getByRole("button", { name: "Cancel" }).click();
    const key = admin.locator(".row", { hasText: `S-${stamp}` });
    await key.getByRole("button", { name: "Hand out" }).click();
    await admin.getByLabel(/^Deposit \(/).fill("");
    await admin.getByLabel("To a member", { exact: true }).fill("Karla Karte");
    await admin.getByRole("option", { name: /Karla/ }).first().click();
    await sign(admin);
    await admin.locator("form").getByRole("button", { name: "Hand out" }).click();
    await expect(key).toContainText("issued");
    await expect(key).not.toContainText("deposit");
    await key.getByRole("button", { name: "Report lost" }).click();
    await expect(key).toContainText("Report key");
    await expect(key.locator(".state")).toHaveText("issued");
    await key.getByRole("button", { name: "Report lost" }).click();
    await expect(key.locator(".state")).toHaveText("lost");
    await key.getByRole("button", { name: "Edit" }).click();
    await admin.getByRole("button", { name: "Delete key" }).click();
    await admin.getByRole("button", { name: "Delete key" }).click();
    await expect(key).toHaveCount(0);
  });
}

test("halls alone: the coaches' links are made on the halls' page", async ({ admin, api }) => {
  const before = await api<Record<string, boolean>>("GET", "/public/club/modules");
  try {
    await api("PATCH", "/club/modules", { ...Object.fromEntries(Object.keys(before).map((m) => [m, false])), facilities: true });
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/facilities");
    await admin.getByRole("link", { name: "Coach links" }).click();
    await expect(admin).toHaveURL(/facilities\/links$/);
    await expect(admin.getByRole("alert")).toHaveCount(0);
    await expectNoOverflow(admin, "the coaches' links");
  } finally {
    await api("PATCH", "/club/modules", before);
  }
});

test("halls on the website: the first facility's week in one request, another one on choice", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { homepage: true, facilities: true });
  const stamp = Date.now();
  await api("POST", "/facilities", { name: `Arena ${stamp}`, kind: "hall", public: true });
  await api("POST", "/facilities", { name: `Zelt ${stamp}`, kind: "other", public: true });
  const calendar = await api<{ id: number; slug: string; updated_at: string }>("POST", "/homepage/pages", { kind: "calendar", title: `Termine ${stamp}` });
  await api("POST", "/homepage/status", { kind: "page", id: calendar.id, status: "published", updated_at: calendar.updated_at });
  const page = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(page, problems);
  const asked: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/public/facilities/occupancy?")) asked.push(r.url());
  });
  await page.goto(`/${calendar.slug}`);
  const box = page.locator("section.occupancy");
  await expect(box.locator(".day")).toHaveCount(7);
  expect(asked).toHaveLength(1);
  await box.getByRole("combobox").selectOption({ label: `Zelt ${stamp}` });
  await expect.poll(() => asked.length).toBe(2);
  expect(asked[1]).toContain("facility_id=");
  await expectNoOverflow(page, "the halls on the website");
  expect(problems).toEqual([]);
  await page.close();
  await api("PATCH", "/club/modules", { homepage: false });
});

test("halls on the coach's phone: ask for a third, the board approves", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { facilities: true });
  const stamp = Date.now();
  const hall = await api<{ id: number }>("POST", "/facilities", { name: `Sporthalle ${stamp}`, kind: "hall" });
  await api("POST", "/facilities", { name: "Drittel C", kind: "part", parent_id: hall.id });
  const group = await api<{ id: number }>("POST", "/groups", { name: `U10 Halle ${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Hella", last_name: "Hallenmeister",
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Hella" })).toBeVisible();
  await phone.getByRole("button", { name: "Halls", exact: true }).click();
  await phone.getByRole("combobox", { name: /^Facility/ }).selectOption({ label: `Sporthalle ${stamp} – Drittel C` });
  await expectNoOverflow(phone, "the coach's week of a hall");
  await phone.getByRole("button", { name: "Ask for a facility" }).click();
  await phone.getByLabel("Title", { exact: true }).fill(`Zusatztraining ${stamp}`);
  await phone.getByLabel("First day", { exact: true }).fill(daysAhead(3));
  await phone.getByRole("button", { name: "Check" }).click();
  await expect(phone.getByText("Nothing in the way.")).toBeVisible();
  await expectNoOverflow(phone, "the coach's request");
  await phone.getByRole("button", { name: "Send request" }).click();
  await expect(phone.getByText("Your request was sent")).toBeVisible();
  await expect(phone.locator(".row", { hasText: `Zusatztraining ${stamp}` })).toContainText("requested");
  // the board decides
  await admin.goto("/admin/facilities/bookings");
  const row = admin.locator(".row", { hasText: `Zusatztraining ${stamp}` });
  await row.getByRole("button", { name: "Decide …" }).click();
  await row.getByRole("button", { name: "Approve" }).click();
  await expect(admin.locator(".row", { hasText: `Zusatztraining ${stamp}` })).not.toContainText("Asked by");
  await phone.reload();
  await phone.getByRole("button", { name: "Halls", exact: true }).click();
  await expect(phone.locator(".row", { hasText: `Zusatztraining ${stamp}` })).toContainText("approved");
  expect(problems).toEqual([]);
  await phone.close();
});

test("qualifications at phone size: dashboard, a person with a licence and a certificate note, the coach's own view", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { qualifications: true });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `Minis ${stamp}` });
  const coach = await api<{ id: number }>("POST", "/members", { first_name: "Quirin", last_name: `Qualifiziert${LONG}${stamp}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "coach", since: "2020-01-01" }] });
  await api("POST", "/members", { first_name: "Mia", last_name: `Mini${stamp}`, birth_date: daysAgo(8 * 365),
    joined_on: daysAgo(400), groups: [{ group_id: group.id, role: "participant", since: daysAgo(400) }] });
  await api("POST", "/qualifications/types/defaults", {});
  await admin.setViewportSize(PHONE);
  for (const path of ["/admin/qualifications", "/admin/qualifications/types", "/admin/qualifications/settings"]) {
    await admin.goto(path);
    await admin.waitForLoadState("networkidle");
    await expectNoOverflow(admin, path);
  }
  await admin.goto("/admin/qualifications");
  await admin.getByRole("button", { name: new RegExp(`Open Quirin Qualifiziert`) }).click();
  await expect(admin.getByText("Needs an extended police certificate.")).toBeVisible();
  await expectNoOverflow(admin, "a person's qualifications");
  await admin.getByRole("button", { name: "Add a qualification" }).click();
  await admin.getByRole("combobox", { name: "Kind" }).selectOption({ label: "Coach C licence (DOSB)" });
  await admin.getByLabel("Obtained on").fill(daysAgo(30));
  await admin.getByLabel("Number").fill("C-4711");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText(/Coach C licence \(DOSB\) until/)).toBeVisible();
  await admin.getByRole("button", { name: "Note a certificate seen" }).click();
  await admin.getByLabel("Date of issue").fill(daysAgo(10));
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText(/^Certificate of .*, seen on/)).toBeVisible();
  await expect(admin.getByText("valid · counts until")).toBeVisible();
  await expectNoOverflow(admin, "a person with a licence and a certificate note");
  // renewed by mistake: the earlier one stays as history and is the current one again once the renewal is deleted
  await admin.getByRole("button", { name: "Renew" }).click();
  await expect(admin.getByText("92 days", { exact: false })).toBeVisible();
  await admin.getByRole("button", { name: "Save" }).click();
  await admin.getByRole("button", { name: "Earlier ones (1)" }).click();
  await expectNoOverflow(admin, "a person's earlier qualifications");
  await admin.getByRole("button", { name: "Delete", exact: true }).first().click();
  await admin.getByRole("button", { name: "Delete", exact: true }).first().click();
  await expect(admin.getByRole("button", { name: "Earlier ones (1)" })).toHaveCount(0);
  await expect(admin.getByText(/Coach C licence \(DOSB\) until/)).toBeVisible();
  // the coach sees their own, read only
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.getByRole("button", { name: "Qualifications", exact: true }).click();
  await expect(phone.getByText(/Coach C licence \(DOSB\) until/)).toBeVisible();
  await expect(phone.getByText("C-4711", { exact: false })).toBeVisible();
  await expect(phone.getByRole("button", { name: "Add a qualification" })).toHaveCount(0);
  await expectNoOverflow(phone, "the coach's qualifications");
  expect(problems).toEqual([]);
  await phone.close();
});

test("qualifications on the desktop: the member page warns before making somebody coach of a group with minors", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { qualifications: true });
  await api("PATCH", "/qualifications/settings", { lead_check: "warn" });
  const stamp = Date.now();
  const group = await api<{ id: number }>("POST", "/groups", { name: `Bambini ${stamp}` });
  await api("POST", "/members", { first_name: "Ben", last_name: `Bambino${stamp}`, birth_date: daysAgo(6 * 365),
    joined_on: daysAgo(400), groups: [{ group_id: group.id, role: "participant", since: daysAgo(400) }] });
  const helper = await api<{ id: number }>("POST", "/members", { first_name: "Hilde", last_name: `Helfer${stamp}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
  await admin.setViewportSize(DESKTOP);
  await admin.goto(`/admin/members/${helper.id}`);
  await admin.getByLabel("Role").first().selectOption("coach");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByRole("alert")).toContainText(`Bambini ${stamp}`);
  await admin.getByRole("button", { name: "Save anyway" }).click();
  await expect(admin.getByText("Saved.")).toBeVisible();
  await admin.goto("/admin/qualifications");
  await admin.getByLabel("Show").selectOption("problems");
  await expect(admin.getByRole("button", { name: new RegExp(`Open Hilde Helfer${stamp}`) })).toContainText("Police certificate: missing");
  // where a self-declaration is enough, the warning, the dashboard and the form say so
  await api("PATCH", "/qualifications/settings", { helper_needs: "declaration", max_age_months: 4 });
  const second = await api<{ id: number }>("POST", "/members", { first_name: "Dora", last_name: `Declared${stamp}`,
    joined_on: "2020-01-01", groups: [{ group_id: group.id, role: "participant", since: "2020-01-01" }] });
  await admin.goto(`/admin/members/${second.id}`);
  await admin.getByLabel("Role").first().selectOption("helper");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByRole("alert")).toContainText("Without a valid self-declaration");
  await admin.getByRole("button", { name: "Save anyway" }).click();
  await expect(admin.getByText("Saved.")).toBeVisible();
  await admin.goto(`/admin/qualifications?person=${second.id}`);
  await admin.getByRole("button", { name: "Note a certificate seen" }).click();
  await expect(admin.getByText("at most 4 months old when shown", { exact: false })).toBeVisible();
  await admin.getByRole("combobox", { name: "What", exact: true }).selectOption({ label: "Self-declaration signed" });
  await expect(admin.getByText("months old when shown", { exact: false })).toHaveCount(0);
  await expect(admin.getByLabel("Received by")).not.toHaveValue("");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText(/^Self-declaration signed on/)).toBeVisible();
  await admin.goto("/admin/qualifications?person=abc"); // nobody: the list
  await expect(admin.getByRole("button", { name: new RegExp(`Open Dora Declared${stamp}`) })).toContainText("Self-declaration: valid");
  await api("PATCH", "/qualifications/settings", { helper_needs: "certificate", max_age_months: 3 });
});

test("a kind of qualification is deleted only after the question", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { qualifications: true });
  const name = `Kind ${Date.now()}`;
  await api("POST", "/qualifications/types", { name });
  const there = async () => (await api<{ items: { name: string }[] }>("GET", "/qualifications/types")).items.some((x) => x.name === name);
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/qualifications/types");
  await admin.getByRole("button", { name: new RegExp(name) }).click();
  await admin.getByRole("button", { name: "Delete the kind" }).click();
  await expect(admin.getByText("Delete this kind of qualification?")).toBeVisible();
  await expectNoOverflow(admin, "the question before a kind is deleted");
  expect(await there(), "one click deletes nothing").toBe(true);
  await admin.getByRole("button", { name: "Delete the kind" }).click();
  await expect(admin.getByRole("button", { name: new RegExp(name) })).toHaveCount(0);
  expect(await there()).toBe(false);
});

test("qualifications: an archived person's scan opens, nothing else", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { qualifications: true });
  const stamp = Date.now();
  const type = await api<{ id: number }>("POST", "/qualifications/types", { name: `Course ${stamp}` });
  const member = await api<{ id: number }>("POST", "/members", { first_name: "Arno", last_name: `Archived${stamp}`, joined_on: "2020-01-01" });
  const pixel = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
  await api("POST", "/qualifications/records", { member_id: member.id, type_id: type.id, obtained_on: daysAgo(10),
    scan: `data:image/png;base64,${pixel}`, scan_name: "card.png" });
  await api("PATCH", `/members/${member.id}`, { notice_on: daysAgo(30), left_on: daysAgo(2) });
  await api("POST", `/members/${member.id}/archive`, {});
  await admin.setViewportSize(PHONE);
  await admin.goto(`/admin/qualifications?person=${member.id}`);
  await expect(admin.getByText("Archived: read only.")).toBeVisible();
  const download = admin.waitForEvent("download");
  await admin.getByRole("button", { name: "Scan", exact: true }).click();
  expect((await download).suggestedFilename()).toBe("card.jpg");
  await expect(admin.getByRole("button", { name: "Edit", exact: true })).toHaveCount(0);
  await expect(admin.getByRole("button", { name: "Renew" })).toHaveCount(0);
  await expectNoOverflow(admin, "an archived person's qualifications");
});

test("the mailbox password page names a password that is too long instead of cutting it (phone)", async ({ page, problems }) => {
  // no mail server here: only the page's own answer is given
  await page.route("**/api/v1/public/mail/password/page", (route) =>
    route.fulfill({ json: { address: "vera@tsv.example", min_length: 12, max_length: 128 } }));
  await page.setViewportSize(PHONE);
  await page.goto("/mail-password#some-token-0000000000000000000000000000000");
  const save = page.getByRole("button", { name: "Save password" });
  for (const [length, fits] of [[129, false], [128, true]] as const) {
    await page.getByLabel(/^New password/).fill("x".repeat(length));
    await page.getByLabel("Password again").fill("x".repeat(length));
    await expect(page.getByLabel(/^New password/)).toHaveValue("x".repeat(length));
    await expect(page.getByText("At most 128 characters are possible.")).toBeVisible({ visible: !fits });
    if (fits) await expect(save).toBeEnabled();
    else await expect(save).toBeDisabled();
  }
  await expectNoOverflow(page, "the mailbox password page");
  expect(problems).toEqual([]);
});

test("the start page tells the board which part of the nightly job failed (phone)", async ({ admin }) => {
  await admin.route("**/api/v1/members/archive/due", (route) =>
    route.fulfill({ json: { due: 0, failed_jobs: { archive: "2026-12-20", donations: "2026-12-21" } } }));
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/members");
  const note = admin.locator(".failed-jobs");
  await expect(note).toContainText("Archive (since");
  await expect(note).toContainText("Donations");
  await expect(admin.locator(".archive-due")).toHaveCount(0);
  await expectNoOverflow(admin, "the start page with a failed nightly job");
});

test("the treasurer changes bank data and only reads the rest of a member", async ({ page, api, admin }) => {
  void admin;
  const login = `kasse${Date.now()}`;
  await api("POST", "/admin-users", { login, password: ADMIN.password, roles: ["treasurer"] });
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Rea", last_name: "Lesend", joined_on: "2020-01-01" });
  await page.request.post("/api/v1/auth/login", { data: { login, password: ADMIN.password } });
  await page.goto(`/admin/members/${m.id}`);
  await expect(page.getByLabel("First name", { exact: true })).toBeDisabled();
  await expect(page.getByLabel("Place", { exact: true })).toBeDisabled();
  await expect(page.getByLabel("IBAN", { exact: true })).toBeEnabled();
});

test("anniversaries at phone size: a long name of an honour wraps inside the card", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { honours: true });
  const year = new Date().getUTCFullYear();
  const name = `Ehrennadel in Gold mit Brillanten für fünfzig Jahre Mitgliedschaft ${Date.now()}`;
  const kind = await api<{ id: number }>("POST", "/honours/types", { name });
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Jo", last_name: "Jubel", joined_on: `${year - 50}-01-01` });
  await api("POST", "/honours", { member_id: m.id, type_id: kind.id, years: 50, honoured_on: `${year}-01-01` });
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/honours");
  await expect(admin.getByText(name)).toBeVisible();
  await expectNoOverflow(admin, "/admin/honours (long name)");
});
