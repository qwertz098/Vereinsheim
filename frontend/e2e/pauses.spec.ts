// A resting membership in a real browser: entered on the member's page, marked and found in the list, taken away
// again; on the desktop and on a phone. Then the coach's list, what the treasurer sees, and the settings.
import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";
import { ADMIN } from "./global-setup";

for (const [size, viewport] of [["desktop", DESKTOP], ["phone", PHONE]] as const) {
  test(`a membership rests: entered, found in the list, taken away (${size})`, async ({ admin, api }) => {
    await admin.setViewportSize(viewport);
    const last = `Ruhe${size}${Date.now()}`;
    const m = await api<{ id: number }>("POST", "/members", { first_name: "Mia", last_name: last, birth_date: "1990-04-04", joined_on: "2020-01-01" });
    await admin.goto(`/admin/members/${m.id}`);
    await admin.getByRole("button", { name: "Let the membership rest" }).click();
    await admin.getByLabel("Resting from").fill("2026-01-01");
    await expectNoOverflow(admin, "the member's page");
    if (process.env.SHOTS) await admin.getByRole("heading", { name: "Resting membership" }).locator("..").screenshot({ path: `${process.env.SHOTS}/member-${size}.png` });
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(admin.getByRole("heading", { level: 1 }).getByText("resting")).toBeVisible();
    await admin.goto(`/admin/members?status=paused&q=${last}`);
    await expect(admin.getByRole("row", { name: last }).getByText("resting", { exact: true })).toBeVisible();
    await expectNoOverflow(admin, "the list");
    await admin.getByRole("link", { name: `${last}, Mia` }).click();
    await admin.getByLabel("Resting from").locator("xpath=ancestor::div[contains(@class,'row-line')]").getByRole("button", { name: "Remove" }).click();
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(admin.getByRole("heading", { level: 1 }).getByText("resting")).toHaveCount(0);
  });
}

test("a resting member on the coach's list: marked, last, left out by the button for everybody else", async ({ admin, api, browser }) => {
  void admin;
  await api("PATCH", "/club/modules", { attendance: true });
  const group = await api<{ id: number }>("POST", "/groups", { name: `Ruhende ${Date.now()}` });
  const join = (first: string, role: string, pauses: object[] = []) =>
    api<{ id: number }>("POST", "/members", { first_name: first, last_name: "Liste", joined_on: "2020-01-01", pauses, groups: [{ group_id: group.id, role, since: "2020-01-01" }] });
  const coach = await join("Cora", "coach");
  await join("Anna", "participant", [{ first_day: "2026-01-01" }]);
  await join("Wim", "participant");
  for (const weekday of [0, 1, 2, 3, 4, 5, 6]) {
    await api("POST", "/attendance/schedules", { group_id: group.id, weekday, start_time: "17:00", end_time: "18:30", place: "Halle", valid_from: "2026-01-01" });
  }
  const link = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const phone = await browser.newPage({ viewport: PHONE });
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.locator("button.row.open").first().click();
  const people = phone.locator("ul.people > li");
  await expect(people).toHaveText([/Cora Liste/, /Wim Liste/, /Anna Liste.*resting/]);
  await phone.getByRole("button", { name: "Everybody else present" }).click();
  const present = (name: string) => phone.getByRole("group", { name }).locator("button.present");
  await expect(present("Wim Liste")).toHaveAttribute("aria-pressed", "true");
  await expect(present("Anna Liste")).toHaveAttribute("aria-pressed", "false");
  await present("Anna Liste").click(); // came all the same
  await phone.getByRole("button", { name: "Save", exact: true }).click();
  await expect(phone.getByRole("status")).toHaveText("Saved.");
  await expect(present("Anna Liste")).toHaveAttribute("aria-pressed", "true");
  await expectNoOverflow(phone, "/coach (session)");
  if (process.env.SHOTS) await phone.screenshot({ path: `${process.env.SHOTS}/coach.png` });
  expect(problems).toEqual([]);
  await phone.close();
});

test("the treasurer reads the times of a resting membership and cannot change them", async ({ page, api, admin }) => {
  void admin;
  const login = `kasseruht${Date.now()}`;
  await api("POST", "/admin-users", { login, password: ADMIN.password, roles: ["treasurer"] });
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Rea", last_name: "Ruhend", joined_on: "2020-01-01", pauses: [{ first_day: "2026-01-01" }] });
  await page.request.post("/api/v1/auth/login", { data: { login, password: ADMIN.password } });
  await page.goto(`/admin/members/${m.id}`);
  await expect(page.getByLabel("Resting from")).toHaveValue("2026-01-01");
  await expect(page.getByLabel("Resting from")).toBeDisabled();
  await expect(page.getByRole("button", { name: "Let the membership rest" })).toBeDisabled();
});

test("the settings of resting memberships are saved: fee, work hours, anniversaries, federation report", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { fees: true, workhours: true, honours: true });
  await admin.goto("/admin/fees/settings");
  const percent = admin.getByLabel("Fee while a membership rests (percent)");
  await percent.fill("25");
  await percent.locator("xpath=ancestor::form").getByRole("button", { name: "Save", exact: true }).first().click();
  await expect.poll(async () => (await api("GET", "/fees/settings")).paused_percent).toBe(25);
  for (const [page, label, path, key] of [
    ["workhours/settings", "No hours are owed for months in which the membership rests", "/workhours/settings", "paused_free"],
    ["honours/settings", "Times in which a membership rests count for anniversaries", "/honours/settings", "count_paused"],
    ["reports/report", "Report members whose membership rests", "/statistics/settings", "report_paused"],
  ] as const) {
    await admin.goto(`/admin/${page}`);
    const summary = admin.locator("details.settings > summary");
    const box = admin.getByLabel(label);
    if (page.startsWith("reports")) await summary.click();
    await expect(box).toBeChecked();
    await box.uncheck();
    await box.locator("xpath=ancestor::form").getByRole("button", { name: "Save", exact: true }).click();
    await expect.poll(async () => (await api("GET", path))[key], page).toBe(false);
    await api("PATCH", path, { [key]: true });
  }
  await api("PATCH", "/fees/settings", { paused_percent: 0 });
});
