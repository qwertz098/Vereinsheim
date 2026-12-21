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
  await phone.getByLabel("For").first().selectOption({ label: "Kim" });
  await expect(grill.getByText("Signed up", { exact: true })).toBeVisible();
  await expectNoOverflow(phone, "the helper page with sign-ups");
  // hours done without a shift, for the board to confirm
  await phone.getByLabel("Hours", { exact: true }).fill("1:30");
  await phone.getByLabel("What was done").fill("Trikots gewaschen");
  await phone.getByRole("button", { name: "Report", exact: true }).click();
  await expect(phone.getByText("Thank you! The hours count once the club confirms them.")).toBeVisible();
  await expect(phone.getByText("Reported and not confirmed yet: 1:30 h.")).toBeVisible();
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
