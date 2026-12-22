// The members' area in a real browser: a parent opens their personal link on the phone, sees themselves and their
// child, chooses a password and comes back with it; a link that works once asks before it is used; the administration
// makes, replaces and blocks accesses.
import type { Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft";
const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

/** Every tab of the area at the page's width, in the language it has. */
async function everyTab(page: Page, where: string): Promise<void> {
  const tabs = page.locator("nav.tabs a");
  await expect(tabs.first()).toBeVisible();
  for (let i = 0; i < (await tabs.count()); i++) {
    await tabs.nth(i).click();
    await expect(page.locator("main h1")).toBeVisible();
    await expectNoOverflow(page, `${where}, tab ${i}`);
  }
}

test("a parent uses the personal link on the phone, chooses a password and signs in with it", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { memberarea: true, homepage: true });
  const stamp = Date.now();
  const mum = await api<{ id: number }>("POST", "/members", { first_name: "Mara", last_name: `Bereich${stamp}`, birth_date: "1985-04-04",
    joined_on: "2020-01-01", email: `mara${LONG}${stamp}@example.org`, street: `Straße${LONG} 1`, postcode: "80331", city: "München" });
  await api("POST", "/members", { first_name: "Kim", last_name: `Bereich${stamp}`, birth_date: inDays(-9 * 365), joined_on: "2020-01-01",
    contacts: [{ kind: "guardian", name: `Mara Bereich${stamp}`, email: `mara${LONG}${stamp}@example.org`, phone: "089 1234" }] });
  await api("POST", "/homepage/events", { title: `Helferabend${LONG}${stamp}`, start_date: inDays(1), start_time: "19:00", place: "Vereinsheim",
    body: "Bitte pünktlich.", members_only: true, publish: true });
  const link = await api<{ path: string }>("POST", "/memberarea/link", { key: `m${mum.id}` });
  const context = await browser.newContext({ viewport: PHONE });
  const phone = await context.newPage();
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Hello Mara" })).toBeVisible();
  expect(new URL(phone.url()).hash).toBe(""); // the token is on no screenshot
  await expect(phone.getByText("For members only").first()).toBeVisible();
  await everyTab(phone, "the members' area");
  // the child's data
  await phone.getByRole("link", { name: "My data" }).click();
  await phone.getByLabel("Whose data").selectOption({ label: `Kim Bereich${stamp}` });
  await expect(phone.getByText("Parent or guardian")).toBeVisible();
  await phone.reload(); // the address keeps who is shown
  await expect(phone.getByText("Parent or guardian")).toBeVisible();
  // a password
  await phone.getByRole("link", { name: "Access", exact: true }).click();
  await phone.getByLabel("Sign-in name", { exact: true }).fill(`mara${stamp}`);
  await phone.getByLabel("New password").fill("long enough pass");
  await phone.getByLabel("Repeat password").fill("long enough pas");
  await expect(phone.getByText("The two passwords differ.")).toBeVisible();
  await phone.getByLabel("Repeat password").fill("long enough pass");
  await phone.getByRole("button", { name: "Save" }).click();
  await expect(phone.getByText("The password is saved.")).toBeVisible();
  await phone.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(phone.getByRole("heading", { name: "Members' area" })).toBeVisible();
  await expectNoOverflow(phone, "the sign-in");
  await phone.getByLabel("Sign-in name or e-mail address").fill(`mara${stamp}`);
  await phone.getByLabel("Password", { exact: true }).fill("wrong password");
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("alert")).toBeVisible();
  await phone.getByLabel("Password", { exact: true }).fill("long enough pass");
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("heading", { name: "Hello Mara" })).toBeVisible();
  // German, both address forms
  await phone.evaluate(() => localStorage.setItem("vh-locale", "de"));
  for (const [address, text] of [["du", "du selbst"], ["sie", "Sie selbst"]] as const) {
    await api("PATCH", "/club/texts", { address });
    await phone.goto("/my");
    await expect(phone.getByText(text)).toBeVisible();
    await everyTab(phone, `the members' area in German (${address})`);
  }
  await phone.setViewportSize(DESKTOP);
  await everyTab(phone, "the members' area on the desktop");
  // blocked by the club while signed in: the next step leads to the sign-in
  const row = (await api<{ items: { account_id: number }[] }>("GET", `/memberarea/access?q=Mara+Bereich${stamp}`)).items[0];
  await api("POST", `/memberarea/accounts/${row?.account_id}/block`);
  await phone.locator("nav.tabs a", { hasText: "Meine Daten" }).click();
  await expect(phone.getByRole("button", { name: "Anmelden", exact: true })).toBeVisible();
  expect(problems).toEqual([]);
  await context.close();
});

test("a link that works once asks first, and says so when it is used up", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { memberarea: true });
  await api("PATCH", "/memberarea/settings", { link: false });
  const tom = await api<{ id: number }>("POST", "/members", { first_name: "Tom", last_name: `Einmal${Date.now()}`, birth_date: "1985-04-04", joined_on: "2020-01-01" });
  const link = await api<{ path: string }>("POST", "/memberarea/link", { key: `m${tom.id}` });
  await api("PATCH", "/memberarea/settings", { link: true });
  const context = await browser.newContext({ viewport: PHONE });
  const phone = await context.newPage();
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Sign in now?" })).toBeVisible();
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("heading", { name: "Hello Tom" })).toBeVisible();
  await context.clearCookies();
  await phone.goto("/"); // the same address with another fragment would not load the page again
  await phone.goto(link.path);
  await phone.getByRole("button", { name: "Sign in" }).click();
  await expect(phone.getByRole("alert")).toBeVisible();
  await expect(phone.getByRole("heading", { name: "Members' area" })).toBeVisible();
  expect(problems).toEqual([]);
  await context.close();
});

test("the administration makes, replaces and blocks an access, on the phone too", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { memberarea: true });
  const name = `Zugang${LONG}${Date.now()}`;
  await api("POST", "/members", { first_name: "Zoe", last_name: name, birth_date: "1985-04-04", joined_on: "2020-01-01" });
  for (const size of [DESKTOP, PHONE]) {
    await admin.setViewportSize(size);
    await admin.goto("/admin/memberarea");
    await admin.getByLabel("Name or e-mail address").fill(name);
    const row = admin.locator("table.list tbody tr", { hasText: name }).first();
    if (size === DESKTOP) await row.getByRole("button", { name: "Make link" }).click();
    else {
      await row.getByRole("button", { name: "Allow again" }).click();
      await row.getByRole("button", { name: "Make link" }).click();
      await row.getByRole("alertdialog").getByRole("button", { name: "Make link" }).click();
    }
    await expect(admin.locator("code.link")).toContainText("/my#");
    await expectNoOverflow(admin, "the accesses");
    await row.getByRole("button", { name: "Block" }).click();
    await row.getByRole("alertdialog").getByRole("button", { name: "Block" }).click();
    await expect(row.getByText("blocked")).toBeVisible();
    await expect(admin.locator("code.link")).toHaveCount(0);
  }
});

test("a sign-in that ended says why, and asking for a link by e-mail tells nothing about the address", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { memberarea: true });
  const stamp = Date.now();
  const kid = await api<{ id: number }>("POST", "/members", { first_name: "Kim", last_name: `Bald${stamp}`, birth_date: inDays(-9 * 365), joined_on: "2020-01-01",
    contacts: [{ kind: "guardian", name: `Eva Bald${stamp}`, email: `eva${stamp}@example.org` }] });
  const row = (await api<{ items: { key: string }[] }>("GET", `/memberarea/access?q=Eva+Bald${stamp}`)).items[0];
  const link = await api<{ path: string }>("POST", "/memberarea/link", { key: row?.key });
  const context = await browser.newContext({ viewport: PHONE });
  const phone = await context.newPage();
  const problems: string[] = [];
  await watch(phone, problems);
  // this server sends no e-mail: the page is told that it could
  await phone.route("**/public/my/options", (r) => r.fulfill({ json: { login: true, mail: true, demo: false } }));
  await phone.route("**/public/my/mail-link", (r) => r.fulfill({ json: { ok: true } }));
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: `Hello Eva Bald${stamp}` })).toBeVisible();
  await api("PATCH", `/members/${kid.id}`, { birth_date: "1990-01-01" });
  await phone.getByRole("link", { name: "My data" }).click();
  await expect(phone.getByRole("alert")).toContainText("shows nothing any more"); // not just "sign in"
  await expect(phone.getByRole("heading", { name: "Members' area" })).toBeFocused();
  await expectNoOverflow(phone, "the sign-in with a link by e-mail");
  await phone.getByLabel("E-mail address", { exact: true }).fill("somebody@example.org");
  await phone.getByRole("button", { name: "Send link" }).click();
  await expect(phone.getByText("If the club knows this address")).toBeVisible();
  expect(problems).toEqual([]);
  await context.close();
});

test("a used link and an hour gone by: still signed in, and the current password is asked for", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { memberarea: true });
  await api("PATCH", "/memberarea/settings", { link: false });
  try {
    const stamp = Date.now();
    const mara = await api<{ id: number }>("POST", "/members", { first_name: "Mara", last_name: `Einmal${stamp}`, birth_date: "1985-05-05", joined_on: "2020-01-01" });
    const link = await api<{ path: string }>("POST", "/memberarea/link", { key: `m${mara.id}` });
    const context = await browser.newContext({ viewport: PHONE });
    const phone = await context.newPage();
    // the server is just starting when the link is used: trying again keeps the choice "do not stay signed in"
    let asked = 0;
    const bodies: unknown[] = [];
    await phone.route("**/public/my/open", async (r) => {
      bodies.push(r.request().postDataJSON());
      await (asked++ ? r.continue() : r.fulfill({ status: 503, json: { code: "busy", detail: "starting" } }));
    });
    await phone.goto(link.path);
    await phone.getByRole("button", { name: "Sign in" }).click();
    await phone.getByRole("button", { name: "Try again" }).click();
    await expect(phone.getByRole("heading", { name: "Hello Mara" })).toBeVisible();
    expect(bodies.map((b) => (b as { stay: boolean }).stay)).toEqual([false, false]);

    await phone.goto("/");
    await phone.goto(link.path); // the same e-mail opened again
    await phone.getByRole("button", { name: "Sign in" }).click();
    await expect(phone.getByRole("heading", { name: "Hello Mara" })).toBeVisible();
    await expect(phone.getByRole("alert")).toBeVisible();

    await phone.getByRole("link", { name: "Access" }).click();
    await expect(phone.getByRole("alert")).toHaveCount(0);
    await phone.route("**/public/my/access", (r) => (r.request().method() === "PUT"
      ? r.fulfill({ status: 400, json: { code: "ma_old_password", detail: "Please enter the current password too." } }) : r.continue()));
    await phone.getByLabel("Sign-in name", { exact: true }).fill(`einmal${stamp}`);
    await phone.getByLabel("New password").fill("long enough pass");
    await phone.getByLabel("Repeat").fill("long enough pass");
    await phone.getByRole("button", { name: "Save" }).click();
    await expect(phone.getByLabel("Current password")).toBeVisible();
    await expect(phone.getByLabel("Sign-in name", { exact: true })).toHaveValue(`einmal${stamp}`);
    await context.close();
  } finally {
    await api("PATCH", "/memberarea/settings", { link: true });
  }
});
