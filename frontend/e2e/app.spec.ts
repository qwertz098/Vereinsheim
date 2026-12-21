// The web app in a real browser against the real server: sign-in, members at phone size and on the desktop, a fee
// run, the public sign-up with a drawn signature, a cancellation link, the language switch, and on every page: no
// sideways scrolling at 390 px, no console error, no CSP violation (fixtures.ts).
import { ADMIN } from "./global-setup";
import { DESKTOP, expect, expectNoOverflow, PHONE, sign, test, watch } from "./fixtures";

const CREDITOR = { creditor_name: "TSV Beispiel 1890 e.V.", creditor_iban: "DE02120300000000202051",
  creditor_id: "DE98ZZZ09999999999" };

test("sign in, switch the language, sign out", async ({ page, problems }) => {
  void problems;
  await page.goto("/admin/login");
  await page.getByLabel("Language").selectOption("de");
  await expect(page.getByRole("button", { name: "Anmelden" })).toBeVisible();
  await page.getByLabel("Benutzername").fill(ADMIN.login);
  await page.getByLabel("Passwort").fill("wrong password!");
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByText("Benutzername oder Passwort falsch.")).toBeVisible();
  await page.getByLabel("Passwort").fill(ADMIN.password);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(/\/admin\/members$/);
  await expect(page.getByRole("link", { name: "Mitglieder" }).first()).toBeVisible();
  await page.getByLabel("Language").or(page.getByLabel("Sprache")).first().selectOption("en");
  await expect(page.getByRole("heading", { name: "Members", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/admin\/login/);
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
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin).toHaveURL(/\/admin\/members\/\d+$/);
    await expect(admin.getByLabel("IBAN")).toHaveValue("");  // never shown again, only masked
    await admin.getByLabel("Place").fill("Öhringen");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.", { exact: true })).toBeVisible();
    const id = admin.url().split("/").pop();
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
  await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  await api("POST", "/members", { first_name: "Jo", last_name: "Zahler", joined_on: "2020-01-01",
    iban: "DE89370400440532013000", account_holder: "Jo Zahler", mandate_signed_on: "2026-11-01" });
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
  stranger.once("dialog", (d) => void d.accept()); // "Really cancel? The membership ends on …"
  await stranger.getByRole("button", { name: "Cancel membership" }).click();
  await expect(stranger.getByRole("heading", { name: "Cancelled" })).toBeVisible();
  const after = await api<{ left_on: string | null; notice_on: string | null }>("GET", `/members/${m.id}`);
  expect(after.left_on).not.toBeNull();
  await stranger.reload();
  await expect(stranger.getByRole("heading", { name: "This link does not work" })).toBeVisible();
  expect(problems).toEqual([]);
  await stranger.close();
});

const ADMIN_PAGES = ["/admin/members", "/admin/members/new", "/admin/families", "/admin/structure", "/admin/fees/runs",
  "/admin/fees/rates", "/admin/fees/settings", "/admin/portal", "/admin/consents", "/admin/messages",
  "/admin/messages/settings", "/admin/settings", "/admin/settings/account", "/admin/settings/look",
  "/admin/settings/modules", "/admin/settings/backup", "/admin/settings/import", "/admin/settings/setup",
  "/admin/settings/api"];

test("no sideways scrolling and no errors on the main pages (phone)", async ({ admin }) => {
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
