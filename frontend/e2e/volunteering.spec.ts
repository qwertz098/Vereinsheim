// Work hours and honours in a real browser: a member signs up for a shift on the phone through their helper link (for
// themselves and their child, the waiting list, cancelling, reporting hours), the lead confirms who helped, and the
// administration's tabs of both modules stay inside 390 px and work on the desktop.
import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";

function inDays(days: number): string {
  return new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
}

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft";

test("a member signs up for a festival shift on the phone, with the family and the waiting list", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { workhours: true });
  const stamp = Date.now();
  const mum = await api<{ id: number }>("POST", "/members", { first_name: "Mara", last_name: `Helfer${stamp}`, birth_date: "1985-04-04", joined_on: "2020-01-01" });
  const kid = await api<{ id: number }>("POST", "/members", { first_name: "Kim", last_name: `Helfer${stamp}`, birth_date: "2014-04-04", joined_on: "2020-01-01" });
  await api("POST", "/families", { name: `Helfer${stamp}`, member_ids: [mum.id, kid.id], payer_member_id: mum.id });
  await api("POST", "/workhours/tasks", { name: `Sommerfest${LONG}${stamp}`, day: inDays(30), place: `Platz${LONG}`,
    slots: [{ label: `Grill${LONG}`, start_time: "12:00", end_time: "15:00", needed: 1 }, { label: "Kuchen", start_time: "14:00", end_time: "16:00", needed: 2 }] });
  const link = await api<{ items: { path: string }[] }>("POST", "/workhours/links", { member_ids: [mum.id] });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.items[0]?.path ?? "");
  await expect(phone.getByRole("heading", { name: "Hello Mara" })).toBeVisible();
  await expectNoOverflow(phone, "the helper page");
  const grill = phone.locator(".slots > li", { hasText: `Grill${LONG}` });
  await grill.getByRole("button", { name: "Sign up" }).click();
  await expect(grill.getByText("Signed up", { exact: true })).toBeVisible();
  // the child: the grill is full, so the waiting list
  await phone.getByLabel("For").first().selectOption({ label: "Kim" });
  await grill.getByRole("button", { name: "Join the waiting list" }).click();
  await expect(grill.getByText("On the waiting list", { exact: true })).toBeVisible();
  // Mara cancels: Kim moves up
  await phone.getByLabel("For").first().selectOption({ label: "Mara" });
  await grill.getByRole("button", { name: "Cancel" }).click();
  // it asks first: a slip of the thumb must not give the place to the next in line
  await expect(grill.getByRole("alertdialog")).toContainText("Mara: cancel “Sommerfest");
  await grill.getByRole("button", { name: "Close" }).click();
  await expect(grill.getByText("Signed up", { exact: true })).toBeVisible();
  await grill.getByRole("button", { name: "Cancel" }).click();
  await grill.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
  await phone.getByLabel("For").first().selectOption({ label: "Kim" });
  await expect(grill.getByText("Signed up", { exact: true })).toBeVisible();
  await expectNoOverflow(phone, "the helper page with sign-ups");
  // hours done without a shift, for the board to confirm
  await phone.getByLabel("Hours", { exact: true }).fill("1:30");
  await phone.getByLabel("What was done").fill("Trikots gewaschen");
  await phone.getByRole("button", { name: "Report", exact: true }).click();
  await expect(phone.getByText("Thank you! The hours count once the club confirms them.")).toBeVisible();
  await expect(phone.getByText("Reported and not confirmed yet: 1:30 h.")).toBeVisible();
  // the same page in German, in the club's address form
  await api("PATCH", "/club/texts", { address: "du" });
  await phone.evaluate(() => localStorage.setItem("vh-locale", "de"));
  await phone.reload();
  await expect(phone.getByRole("heading", { name: "Deine Eintragungen" })).toBeVisible();
  await expectNoOverflow(phone, "the helper page in German");
  await api("PATCH", "/club/texts", { address: "sie" });
  await phone.reload();
  await expect(phone.getByRole("heading", { name: "Ihre Eintragungen" })).toBeVisible();
  expect(problems).toEqual([]);
  await phone.close();
});

test("the lead confirms who helped on the phone, the board sees the hours and the year", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { workhours: true });
  const stamp = Date.now();
  const lead = await api<{ id: number }>("POST", "/members", { first_name: "Lea", last_name: `Leitung${stamp}`, joined_on: "2020-01-01", birth_date: "1980-01-01" });
  const helper = await api<{ id: number }>("POST", "/members", { first_name: "Hans", last_name: `Hilft${stamp}`, joined_on: "2020-01-01", birth_date: "1980-01-01" });
  const task = await api<{ id: number; slots: { id: number }[] }>("POST", "/workhours/tasks", { name: `Arbeitseinsatz ${stamp}`, day: inDays(-1),
    lead_member_id: lead.id, open: false, slots: [{ label: "Hecke", start_time: "09:00", end_time: "12:00", needed: 2 }] });
  await api("POST", `/workhours/slots/${task.slots[0]?.id}/signups`, { member_id: helper.id });
  const link = await api<{ items: { path: string }[] }>("POST", "/workhours/links", { member_ids: [lead.id] });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.items[0]?.path ?? "");
  await expect(phone.getByRole("heading", { name: "Shifts you lead" })).toBeVisible();
  await phone.getByRole("group", { name: `Hans Hilft${stamp}` }).getByRole("button", { name: "Helped" }).click();
  await phone.getByRole("button", { name: "Save", exact: true }).click();
  await expect(phone.getByRole("group", { name: `Hans Hilft${stamp}` }).getByRole("button", { name: "Helped" })).toHaveAttribute("aria-pressed", "true");
  await expectNoOverflow(phone, "the lead's shifts");
  expect(problems).toEqual([]);
  await phone.close();
  await admin.setViewportSize(DESKTOP);
  await admin.goto("/admin/workhours/hours");
  await expect(admin.getByRole("cell", { name: `Hans Hilft${stamp}` })).toBeVisible();
  await admin.goto(`/admin/workhours?task=${task.id}`);
  await expect(admin.getByRole("heading", { name: `Arbeitseinsatz ${stamp}`, exact: true })).toBeVisible();
  await expect(admin.getByText("Helped").first()).toBeVisible();
});

test("work hours and honours: every tab inside 390 px and on the desktop", async ({ admin, api }) => {
  test.setTimeout(120_000); // twenty pages
  await api("PATCH", "/club/modules", { workhours: true, honours: true });
  const stamp = Date.now();
  const year = new Date().getFullYear();
  const old = await api<{ id: number }>("POST", "/members", { first_name: "Langjährig", last_name: `Treu${LONG}${stamp}`, joined_on: `${year - 25}-01-02`, birth_date: `${year - 70}-02-28` });
  const pin = await api<{ id: number }>("POST", "/honours/types", { name: `Silberne Nadel ${stamp}`, years: 25 });
  await api("POST", "/honours", { member_id: old.id, type_id: pin.id, years: 25, honoured_on: `${year}-01-10`, reason: `Kassenprüfung${LONG}` });
  const task = await api<{ id: number }>("POST", "/workhours/tasks", { name: `Fest${LONG}${stamp}`, day: inDays(20),
    slots: [{ label: `Schicht${LONG}`, start_time: "10:00", end_time: "12:00", needed: 1 }] });
  for (const size of [PHONE, DESKTOP]) {
    await admin.setViewportSize(size);
    for (const path of ["/admin/workhours", `/admin/workhours?task=${task.id}`, "/admin/workhours/hours", "/admin/workhours/year",
      "/admin/workhours/links", "/admin/workhours/settings", "/admin/honours", "/admin/honours/given", "/admin/honours/types",
      "/admin/honours/settings"]) {
      await admin.goto(path);
      await expect(admin.locator("main h1").first()).toBeVisible();
      await admin.waitForLoadState("networkidle");
      await expectNoOverflow(admin, `${path} at ${size.width} px`);
    }
  }
  await admin.goto("/admin/honours");
  await expect(admin.getByText(`Langjährig Treu${LONG}${stamp}`).first()).toBeVisible(); // anniversary and birthday
  await expect(admin.getByRole("button", { name: "Certificate" }).first()).toBeVisible();
});

test("the board changes shifts, hours and honours, and deleting asks first", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { workhours: true, honours: true });
  await admin.setViewportSize(PHONE);
  const stamp = Date.now();
  const who = await api<{ id: number }>("POST", "/members", { first_name: "Hans", last_name: `Aendert${stamp}`, joined_on: "2020-01-01", birth_date: "1980-01-01" });
  const name = `Hans Aendert${stamp}`;
  const task = await api<{ id: number; slots: { id: number }[] }>("POST", "/workhours/tasks", { name: `Fest ${stamp}`, day: inDays(20),
    slots: [{ label: "Grill", start_time: "12:00", end_time: "14:00", needed: 2 }] });
  await api("POST", `/workhours/slots/${task.slots[0]?.id}/signups`, { member_id: who.id });

  // a shift: the times change, the sign-up stays, the counted hours follow; a lead of its own
  await admin.goto(`/admin/workhours?task=${task.id}`);
  await admin.getByRole("button", { name: "Change the shift" }).click();
  const form = admin.locator("form", { hasText: "Change the shift" });
  await form.getByLabel("To", { exact: true }).fill("15:30");
  await form.getByLabel("A lead of its own").fill(`Aendert${stamp}`);
  await form.getByRole("option").first().click();
  await expectNoOverflow(admin, "changing a shift");
  await form.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByRole("heading", { name: "12:00–15:30 · Grill" })).toBeVisible();
  await expect(admin.getByText(`counts 3:30 h · Lead: ${name}`)).toBeVisible();
  await expect(admin.getByRole("button", { name: `Take ${name} off the shift` })).toBeVisible();
  // deleting it asks first
  await admin.getByRole("button", { name: "Delete the shift" }).click();
  await expect(admin.getByText("Delete this shift with everybody on it (1)?")).toBeVisible();
  await expectNoOverflow(admin, "deleting a shift");
  expect((await api<{ slots: unknown[] }>("GET", `/workhours/tasks/${task.id}`)).slots).toHaveLength(1);
  await admin.getByRole("button", { name: "Delete the shift" }).click();
  await expect(admin.getByText("No shifts yet.")).toBeVisible();

  // hours booked by hand
  await api("POST", "/workhours/bookings", { member_id: who.id, day: inDays(0), minutes: 60, note: "Hecke" });
  await admin.goto("/admin/workhours/hours");
  await admin.getByRole("button", { name: `Edit the hours of ${name}` }).click();
  await admin.getByLabel("Hours", { exact: true }).fill("1:45");
  await admin.getByRole("button", { name: "Save", exact: true }).click();
  const row = admin.getByRole("row", { name });
  await expect(row.getByText("1:45")).toBeVisible();
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(row.getByText(`Delete 1:45 h of ${name}?`)).toBeVisible();
  await expectNoOverflow(admin, "deleting hours");
  await row.getByRole("button", { name: "Cancel" }).click();
  await expect(row).toBeVisible();

  // an exemption
  const year = new Date().getFullYear() - 1;
  await api("PUT", "/workhours/exemptions", { member_id: who.id, year, minutes: 0, reason: "Amt" });
  await admin.goto("/admin/workhours/year");
  const exemption = admin.getByRole("listitem").filter({ hasText: name });
  await exemption.getByRole("button", { name: "Remove" }).click();
  await expect(exemption.getByText(`Remove the exemption of ${name}?`)).toBeVisible();
  await exemption.getByRole("button", { name: "Remove" }).click();
  await expect(exemption).toBeHidden();

  // an honour given: the day changes; a birthday honoured shows it and offers no second one
  const kind = await api<{ id: number }>("POST", "/honours/types", { name: `Nadel ${stamp}` });
  await api("POST", "/honours", { member_id: who.id, type_id: kind.id, years: 5, honoured_on: `${year + 1}-01-01` });
  await admin.goto("/admin/honours/given");
  await admin.getByRole("button", { name: `Edit the honour of ${name}` }).click();
  await admin.getByLabel("Day", { exact: true }).fill(`${year + 1}-01-02`);
  await expectNoOverflow(admin, "changing an honour");
  await admin.getByRole("button", { name: "Save the honour" }).click();
  await expect(admin.getByRole("row", { name }).getByText("01/02/")).toBeVisible();
  const old = await api<{ id: number }>("POST", "/members", { first_name: "Olga", last_name: `Rund${stamp}`, joined_on: "2020-01-01", birth_date: `${year + 1 - 80}-01-01` });
  await api("POST", "/honours", { member_id: old.id, type_id: kind.id, occasion: "birthday", years: 80, honoured_on: `${year + 1}-01-01` });
  await admin.goto("/admin/honours");
  const birthday = admin.getByRole("listitem").filter({ hasText: `Olga Rund${stamp}` });
  await expect(birthday.getByText(`Nadel ${stamp}`)).toBeVisible();
  await expect(birthday.getByRole("button", { name: "Certificate" })).toBeVisible();
  await expect(birthday.getByRole("button", { name: /^Honour/ })).toHaveCount(0);
});

test("the helper page: cancelling when the task is closed, accounts apart, thanks for the last report only", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { workhours: true });
  const stamp = Date.now();
  const a = await api<{ id: number }>("POST", "/members", { first_name: "Arno", last_name: `Paar${stamp}`, birth_date: "1985-04-04", joined_on: "2020-01-01" });
  const b = await api<{ id: number }>("POST", "/members", { first_name: "Bea", last_name: `Paar${stamp}`, birth_date: "1986-04-04", joined_on: "2020-01-01" });
  await api("POST", "/families", { name: `Paar${stamp}`, member_ids: [a.id, b.id], payer_member_id: a.id });
  const task = await api<{ id: number; slots: { id: number }[] }>("POST", "/workhours/tasks", { name: `Ernte ${stamp}`, day: inDays(30),
    slots: [{ label: "Keller", start_time: "12:00", end_time: "15:00", needed: 1 }] });
  await api("POST", `/workhours/slots/${task.slots[0]?.id}/signups`, { member_id: a.id });
  await api("PATCH", `/workhours/tasks/${task.id}`, { open: false });
  const lastYear = new Date().getFullYear() - 1;
  await api("POST", "/workhours/bookings", { member_id: a.id, day: `${lastYear}-12-30`, minutes: 75, note: "Silvester" });
  const link = await api<{ items: { path: string }[] }>("POST", "/workhours/links", { member_ids: [a.id] });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.items[0]?.path ?? "");
  await expect(phone.getByText("Your family's hours count together.").first()).toBeVisible();
  // last year is not closed yet: its hours and account are there too
  await expect(phone.getByRole("heading", { name: `Work hours ${lastYear}` })).toBeVisible();
  await expect(phone.getByText("Silvester")).toBeVisible();
  // the task takes no sign-ups any more: the sign-up can still be cancelled
  await phone.getByRole("button", { name: `Cancel for Arno: Ernte ${stamp} · Keller` }).click();
  await phone.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
  await expect(phone.getByRole("heading", { name: "Your sign-ups" })).toBeHidden();
  // the thanks go with the next report, also a refused one
  const send = async (day: string) => {
    await phone.getByLabel("Day", { exact: true }).fill(day);
    await phone.getByLabel("Hours", { exact: true }).fill("1");
    await phone.getByLabel("What was done").fill("Putzen");
    await phone.getByRole("button", { name: "Report", exact: true }).click();
  };
  const thanks = phone.getByText("Thank you! The hours count once the club confirms them.");
  await send(inDays(-1));
  await expect(thanks).toBeVisible();
  await api("PATCH", "/workhours/settings", { report_hours: false });
  await send(inDays(-1));
  await expect(phone.getByText("The club books hours itself.")).toBeVisible();
  await expect(thanks).toBeHidden();
  // everybody for themselves: an account per person and no word about the family
  await api("PATCH", "/workhours/settings", { report_hours: true, family: false });
  await phone.reload();
  const account = phone.getByRole("region", { name: `Work hours ${lastYear + 1}` });
  await expect(account.getByText("Arno")).toBeVisible();
  await expect(account.getByText("Bea")).toBeVisible();
  await expect(phone.getByText("Your family's hours count together.")).toBeHidden();
  await expectNoOverflow(phone, "the helper page with accounts apart");
  await api("PATCH", "/workhours/settings", { family: true });
  expect(problems.filter((x) => !x.includes("409"))).toEqual([]);
  await phone.close();
});
