// One way of asking before a step that cannot be taken back: a question in the page (ConfirmBox, DeleteButton), never
// the browser's dialog (which fails every test, fixtures.ts). The question takes the focus and Escape cancels.
import type { Locator, Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

/** Presses `button` in `row`: the question names what is lost, Escape keeps everything, then the step is confirmed. */
async function ask(page: Page, row: Locator, button: string, question: string | RegExp, where: string): Promise<void> {
  const opener = row.getByRole("button", { name: button, exact: true });
  await opener.click();
  const box = row.getByRole("alertdialog");
  await expect(box).toContainText(question);
  await expect(box).toBeFocused();
  await expectNoOverflow(page, where);
  await page.keyboard.press("Escape");
  await expect(box).toHaveCount(0);
  await expect(opener).toBeFocused();
  await opener.click();
  await box.getByRole("button", { name: button, exact: true }).click();
}

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`deleting asks in the page: fees, website, attendance, links (${label})`, async ({ admin, api }) => {
    test.setTimeout(60_000);
    const stamp = `${label}${Date.now()}`;
    await admin.setViewportSize(size);

    // a draft fee run
    const rates = await api<{ items: unknown[] }>("GET", "/fees/rates");
    if (!rates.items.length) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
    const drafts = async () => (await api<{ items: { id: number; status: string }[] }>("GET", "/fees/runs")).items.filter((r) => r.status === "draft");
    for (const r of await drafts()) await api("DELETE", `/fees/runs/${r.id}`);
    // one whose period has not ended is asked about first, and made only then
    await admin.goto("/admin/fees/runs");
    const form = admin.locator("form.new");
    await form.getByLabel("A day in the period").fill(label === "phone" ? "2035-03-01" : "2036-03-01");
    await ask(admin, form, "Make draft", /This period runs until/, "a period that has not ended");
    await expect(admin.getByRole("button", { name: "Delete run" })).toBeVisible();
    await ask(admin, admin.locator("section.card").first(), "Delete run", "Delete this draft?", "a draft fee run");
    await expect(admin.getByRole("button", { name: "Delete run" })).toHaveCount(0);
    expect(await drafts()).toEqual([]);

    // a rate (a table row with two buttons)
    const category = await api<{ id: number }>("POST", "/fees/categories", { name: `Kategorie ${stamp}`, age_from: null, age_to: null, sort: 0 });
    await admin.goto("/admin/fees/rates");
    const row = admin.locator(".categories li", { hasText: stamp });
    await ask(admin, row, "Delete", `Delete the category Kategorie ${stamp} with its rates?`, "a fee category");
    await expect(row).toHaveCount(0);
    expect((await api<{ items: { id: number }[] }>("GET", "/fees/categories")).items.map((c) => c.id)).not.toContain(category.id);

    // a page of the website
    await api("PATCH", "/club/modules", { homepage: true, attendance: true, portal: true });
    await api("POST", "/homepage/pages", { kind: "page", title: `Seite ${stamp}`, slug: null });
    await admin.goto("/admin/homepage/pages");
    await admin.getByRole("button", { name: `Seite ${stamp}` }).click();
    await ask(admin, admin.locator("form.card"), "Delete", `Delete the page “Seite ${stamp}”?`, "a website page");
    await expect(admin.getByRole("button", { name: `Seite ${stamp}` })).toHaveCount(0);
    await api("PATCH", "/club/modules", { homepage: false });

    // a weekly time and a break, which were deleted without asking
    const group = await api<{ id: number }>("POST", "/groups", { name: `Gruppe ${stamp}` });
    await api("POST", "/attendance/schedules", { group_id: group.id, weekday: 1, start_time: "18:00", end_time: "19:30", valid_from: "2026-01-01" });
    await api("POST", "/attendance/breaks", { group_id: group.id, first_day: "2026-07-01", last_day: "2026-07-31", label: "Sommer" });
    await admin.goto("/admin/attendance/plan");
    const weekly = admin.locator("section", { has: admin.getByRole("heading", { name: `Gruppe ${stamp}` }) }).locator(".row");
    await ask(admin, weekly, "Delete", "sessions already recorded stay", "a weekly time");
    await expect(weekly).toHaveCount(0);
    const pause = admin.locator(".row", { hasText: `Gruppe ${stamp}` });
    await ask(admin, pause, "Delete", "Delete this break?", "a break");
    await expect(pause).toHaveCount(0);

    // a sign-up link, which was withdrawn without asking
    await api("POST", "/portal/links", { label: `Link ${stamp}` });
    await admin.goto("/admin/portal");
    const link = admin.locator("tr", { hasText: `Link ${stamp}` });
    await ask(admin, link, "Withdraw", `Withdraw the link “Link ${stamp}”?`, "a sign-up link");
    await expect(link.getByRole("button", { name: "Withdraw" })).toHaveCount(0);
    await ask(admin, link, "Delete", `Delete the link “Link ${stamp}”?`, "a withdrawn link");
    await expect(link).toHaveCount(0);
  });

  test(`red buttons that turned into another button ask like all others (${label})`, async ({ admin, api }) => {
    const stamp = `${label}${Date.now()}`;
    await admin.setViewportSize(size);
    await api("PATCH", "/club/modules", { competitions: true, coachpay: true, pettycash: true, attendance: true });

    await api("POST", "/pettycash/categories", { name: `Zweck ${stamp}`, kind: "expense" });
    await admin.goto("/admin/pettycash/settings");
    // the name stands in an input: the row by its place in the list
    const names = (await api<{ items: { name: string }[] }>("GET", "/pettycash/categories")).items.map((c) => c.name);
    await expect(admin.locator("tbody tr")).toHaveCount(names.length);
    const category = admin.locator("tbody tr").nth(names.indexOf(`Zweck ${stamp}`));
    await ask(admin, category, "Delete", `Delete the category “Zweck ${stamp}” for good?`, "a petty cash category");
    // the click only starts the request: ask until it is gone
    await expect.poll(async () => (await api<{ items: { name: string }[] }>("GET", "/pettycash/categories")).items.map((c) => c.name)).not.toContain(`Zweck ${stamp}`);

    const box = await api<{ name: string }>("POST", "/pettycash/boxes", { name: `Kasse ${stamp}` });
    await admin.goto("/admin/pettycash/boxes");
    const boxRow = admin.locator("tr", { hasText: box.name });
    await ask(admin, boxRow, "Delete", `Delete the cash box “${box.name}” for good?`, "a cash box");
    await expect(boxRow).toHaveCount(0);

    const event = await api<{ id: number }>("POST", "/competitions/events", { name: `Turnier ${stamp}`, start_date: "2026-05-01" });
    await admin.goto(`/admin/competitions?event=${event.id}`);
    await ask(admin, admin.locator("main"), "Delete competition", `Delete “Turnier ${stamp}” with all entries?`, "a competition");
    await expect(admin.getByText(`Turnier ${stamp}`)).toHaveCount(0);

    const group = await api<{ id: number }>("POST", "/groups", { name: `Satzgruppe ${stamp}` });
    await api("POST", "/coachpay/rates", { scope: "group", scope_id: group.id, role: "coach", unit: "session", amount: 1500, valid_from: "2026-01-01" });
    await admin.goto("/admin/coachpay/rates");
    const rate = admin.locator("tr", { hasText: `Satzgruppe ${stamp}` });
    await ask(admin, rate, "Delete", "Delete this rate?", "a coach rate");
    await expect(rate).toHaveCount(0);

    await admin.goto("/admin/structure");
    const row = admin.locator(".group", { hasText: `Satzgruppe ${stamp}` });
    await ask(admin, row, "Delete", `Delete the group Satzgruppe ${stamp}? Its members stay in the club.`, "a group");
    await expect(row).toHaveCount(0);
    await api("PATCH", "/club/modules", { competitions: false, coachpay: false, pettycash: false });
  });
}

// The send button is busy while the page works; asking and confirming must still send the message.
test("a message is sent after the question in the page", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { messages: true });
  await api("PATCH", "/messages/settings", { smtp_host: "127.0.0.1", smtp_port: 1, smtp_security: "none", sender_address: "club@example.org" });
  await api("POST", "/members", { first_name: "Mia", last_name: `Post${Date.now()}`, joined_on: "2020-01-01", email: `${"mia.".repeat(15)}post@${"verein".repeat(8)}.example.org` }); // breaks in the list
  await admin.goto("/admin/messages/new");
  await admin.getByLabel("Whole club").check();
  await admin.getByLabel("Subject").fill("Summer party");
  await admin.getByLabel("Text", { exact: true }).fill("See you there.");
  await admin.getByRole("button", { name: "Show recipients" }).click();
  await ask(admin, admin.locator("form"), "Send", "Send this message now?", "a message");
  await expect(admin).toHaveURL(/\/admin\/messages\/sent\/\d+$/);
});
