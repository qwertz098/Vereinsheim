// Training, results and the Sports Badge in a real browser: a parent says on the phone that the child cannot come and
// the coach sees it; the coach opens the plan; the results show as a line; the coach enters a result for the badge and
// the parent sees what is missing. Long names, both widths.
import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft";
const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
type Id = { id: number };

test("a parent, a coach and the board share trainings, results and the Sports Badge", async ({ admin, api, browser }) => {
  await api("PATCH", "/club/modules", { memberarea: true, attendance: true, training: true, competitions: true, badges: true });
  const stamp = Date.now();
  const group = await api<Id>("POST", "/groups", { name: `Turnen${LONG}${stamp}` });
  const within = (role: string) => [{ group_id: group.id, role, since: "2020-01-01" }];
  const kid = await api<Id>("POST", "/members", { first_name: "Kim", last_name: `Training${stamp}`, birth_date: inDays(-10 * 365), joined_on: "2020-01-01",
    contacts: [{ kind: "guardian", name: `Mara Training${stamp}`, email: `mara${stamp}@example.org` }], groups: within("participant") });
  const coach = await api<Id>("POST", "/members", { first_name: "Carla", last_name: `Coach${stamp}`, birth_date: "1990-05-01", joined_on: "2020-01-01", groups: within("coach") });
  const day = inDays(2);
  const weekday = (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
  await api("POST", "/attendance/schedules", { group_id: group.id, weekday, start_time: "17:00", end_time: "18:00", place: `Halle${LONG}`, valid_from: inDays(-20) });
  const sessions = await api<{ items: { group_id: number; schedule_id: number }[] }>("GET", `/training/sessions?first=${day}&last=${day}`);
  const schedule = sessions.items.find((x) => x.group_id === group.id)!.schedule_id;
  await api("POST", "/training/plans", { group_id: group.id, day, schedule_id: schedule, note: "geheim", items: [{ phase: "main", title: `Staffel${LONG}`, minutes: 20 }] });
  const jump = await api<Id>("POST", "/competitions/disciplines", { name: `Weitsprung${LONG}${stamp}`, measure: "distance", unit: "m", decimals: 2 });
  for (const [days, result] of [[90, "2.05"], [50, "2.31"], [10, "2.20"]] as const) {
    const event = await api<Id>("POST", "/competitions/events", { name: `Vereinsmessen${LONG}`, start_date: inDays(-days) });
    await api("POST", "/competitions/entries", { event_id: event.id, member_id: kid.id, discipline_id: jump.id, state: "started", result, fee: 700 });
  }

  // the parent on the phone
  const key = (await api<{ items: { key: string }[] }>("GET", `/memberarea/access?q=Mara+Training${stamp}`)).items[0]!.key;
  const link = await api<{ path: string }>("POST", "/memberarea/link", { key });
  const problems: string[] = [];
  const home = await browser.newContext({ viewport: PHONE });
  const phone = await home.newPage();
  await watch(phone, problems);
  await phone.goto(link.path);
  await expect(phone.getByRole("heading", { name: "Next training" })).toBeVisible();
  await phone.getByRole("button", { name: "Cannot come" }).click();
  await expect(phone.getByRole("button", { name: "Take it back" })).toBeVisible();
  await expectNoOverflow(phone, "the start with the next training");

  // the coach sees it, opens the plan and enters a result for the badge
  const made = await api<{ path: string }>("POST", "/coaches", { member_id: coach.id });
  const gym = await browser.newContext({ viewport: PHONE });
  const coachPage = await gym.newPage();
  await watch(coachPage, problems);
  await coachPage.goto(made.path);
  await coachPage.getByRole("button", { name: /1 will not come/ }).click();
  await expect(coachPage.getByText("will not come", { exact: true })).toBeVisible();
  await expectNoOverflow(coachPage, "the coach's list with an absence");
  await coachPage.getByRole("navigation", { name: "Parts" }).getByRole("button", { name: "Training", exact: true }).click();
  await coachPage.locator("button.row.open").filter({ hasText: "one part" }).click();
  await coachPage.getByLabel("Participants may see this plan in the members' area").check();
  await expect(coachPage.getByLabel("Participants may see this plan in the members' area")).toBeChecked();
  await coachPage.getByRole("button", { name: "Sports Badge" }).click();
  await coachPage.getByRole("button", { name: `Kim Training${stamp}` }).click();
  await coachPage.getByRole("button", { name: "Enter a result" }).click();
  await coachPage.getByLabel("Area").selectOption({ label: "Speed" });
  await coachPage.getByLabel("What", { exact: true }).fill(`Laufen${LONG}`);
  await coachPage.getByLabel("Result (e.g. 4:12 min)").fill("6.4 s");
  await coachPage.getByLabel("Reached").selectOption({ label: "Silver (2 points)" });
  await coachPage.getByRole("button", { name: "Save" }).click();
  await expect(coachPage.getByText("3 areas are still missing for bronze.").first()).toBeVisible();
  await expectNoOverflow(coachPage, "the coach's Sports Badge");

  // back to the parent: plan, results as a line, the badge
  await phone.goto("/my/attendance");
  await phone.getByRole("button", { name: "Show plan" }).click();
  await expect(phone.getByText(`Staffel${LONG}`)).toBeVisible();
  await expect(phone.getByText("geheim")).toHaveCount(0);
  await expectNoOverflow(phone, "the training page with a plan");
  await phone.goto("/my/competitions");
  await expect(phone.locator("svg circle")).toHaveCount(3);
  await expect(phone.locator("svg .best")).toHaveText("2.31 m");
  await phone.locator("figure.chart svg").hover();
  await expect(phone.locator(".tip")).toBeVisible();
  await expectNoOverflow(phone, "the results");
  await phone.goto("/my/badges");
  await expect(phone.getByText("3 areas are still missing for bronze.")).toBeVisible();
  await expectNoOverflow(phone, "the Sports Badge");
  for (const tab of ["", "attendance", "competitions", "badges"]) {
    await phone.setViewportSize(DESKTOP);
    await phone.goto(`/my/${tab}`);
    await expect(phone.locator("main h1")).toBeVisible();
    await expectNoOverflow(phone, `/my/${tab} on the desktop`);
  }

  // the board: the person in the list, swimming, a badge, deleting asks first
  await admin.goto("/admin/badges");
  await admin.getByRole("button", { name: `Kim Training${stamp}` }).click();
  await admin.getByRole("button", { name: "Enter swimming" }).click();
  await admin.getByLabel("How shown").fill("25 m");
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText(/25 m · counts until/)).toBeVisible();
  await admin.locator(".editor select").last().selectOption({ label: "Silver" });
  await admin.getByRole("button", { name: "Enter badge" }).click();
  await expect(admin.getByText(/^Silver \d+ awarded$/).first()).toBeVisible();
  for (const size of [PHONE, DESKTOP]) {
    await admin.setViewportSize(size);
    // the menu changes its form a moment after the window
    await expect(() => expectNoOverflow(admin, `the board's Sports Badge at ${size.width}`)).toPass({ timeout: 3000 });
  }
  await admin.locator(".editor .row", { hasText: "25 m" }).getByRole("button", { name: "Delete" }).click();
  await admin.getByText("Delete this proof of swimming?").locator("..").getByRole("button", { name: "Delete" }).click();
  await expect(admin.getByText(/25 m · counts until/)).toHaveCount(0);
  expect(problems).toEqual([]);
  await home.close();
  await gym.close();
});
