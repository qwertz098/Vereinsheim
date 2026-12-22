// The guided procedures in the browser: a new coach from start to finish on the phone, a change of coach with the way
// back from another page, unsaved input, the first set-up, a change of the board, and the layout of every step.
import { faultsAtSizes } from "./faults";
import { ADMIN } from "./global-setup";
import { DESKTOP, expect, PHONE, test } from "./fixtures";

interface Named { id: number }
interface Guide extends Named { steps: { key: string; state: string }[]; finished_on: string | null }
type Api = <T = Record<string, unknown>>(method: string, path: string, data?: unknown) => Promise<T>;

const day = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
const stamp = () => `${Date.now()}`;
const person = (api: Api, first: string, last: string, more = {}) =>
  api<Named>("POST", "/members", { first_name: first, last_name: last, joined_on: "2020-01-01", birth_date: "1990-01-01", ...more });
const groupLedBy = async (api: Api, name: string, member?: number) => {
  const group = await api<Named>("POST", "/groups", { name });
  if (member) await api("PATCH", `/members/${member}`, { groups: [{ group_id: group.id, role: "coach", since: "2024-01-01" }] });
  return group;
};
let before: Record<string, boolean>;
test.beforeEach(async ({ admin, api }) => {
  void admin;
  before = await api("GET", "/public/club/modules");
});
test.afterEach(async ({ api }) => {
  await api("PATCH", "/club/modules", before);
});

test("a new coach on the phone: created on the way, groups, link, briefing, finished", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { attendance: true, qualifications: false, coachpay: false, facilities: false, competitions: false, training: false });
  const id = stamp();
  await groupLedBy(api, `Turnen ${id}`);
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/guides");
  await admin.locator("section", { has: admin.getByRole("heading", { name: "New coach" }) }).getByRole("button", { name: "Start" }).click();
  await admin.getByRole("button", { name: "Not a member yet: add" }).click();
  await admin.getByLabel("First name").fill("Nora");
  await admin.getByLabel("Last name").fill(`Neu${id}`);
  await admin.getByRole("button", { name: "Create member" }).click();
  await expect(admin.getByText(`Nora Neu${id}`)).toBeVisible();
  await admin.locator("section.card", { hasText: "Who becomes a coach?" }).last().getByRole("button", { name: "Start" }).click();

  await expect(admin.getByRole("heading", { name: "Contact details" })).toBeVisible();
  await expect(admin.getByText("Neither e-mail nor phone is on file.")).toBeVisible();
  await admin.getByRole("button", { name: "Not needed" }).click();
  await expect(admin.getByRole("heading", { name: "Groups", exact: true })).toBeVisible();
  await admin.getByLabel(new RegExp(`Turnen ${id}`)).check();
  await admin.getByRole("button", { name: "Assign groups" }).click();
  await expect(admin.getByText("Saved.")).toBeVisible();
  await expect(admin.getByText(`Leads: Turnen ${id}`)).toBeVisible();
  await admin.getByRole("link", { name: "Next", exact: true }).click();
  await expect(admin.getByRole("heading", { name: "Personal link" })).toBeVisible();
  await admin.getByRole("button", { name: "Make link" }).click();
  await admin.getByLabel(/^PIN/).fill("2468");
  await admin.locator("form").getByRole("button", { name: "Make link" }).click();
  await expect(admin.getByText("The personal link works.")).toBeVisible();
  await expect(admin.getByText(`Link for Nora Neu${id}`)).toBeVisible();
  await admin.getByRole("link", { name: "Next", exact: true }).click();
  await admin.getByRole("button", { name: "Done, next" }).click();
  await expect(admin.getByText("All steps are done. The new coach can start.")).toBeVisible();
  await admin.getByRole("button", { name: "Finish procedure" }).click();
  await expect(admin.getByRole("heading", { name: "Finished" })).toBeVisible();
  await expect(admin.getByText(`Nora Neu${id}`)).toBeVisible();
});

test("a change of coach: both change on the day, and another page leads back", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { attendance: true, qualifications: false, coachpay: false, facilities: false, competitions: false, training: false, messages: true });
  const id = stamp();
  const [old, next] = [await person(api, "Olga", `Alt${id}`), await person(api, "Nils", `Neu${id}`)];
  const group = await groupLedBy(api, `Judo ${id}`, old.id);
  const guide = await api<Guide>("POST", "/guides", { kind: "coach_change", leaving: [old.id], joining: [next.id] });
  await admin.setViewportSize(DESKTOP);
  await admin.goto(`/admin/guides/${guide.id}`);
  await expect(admin.getByRole("heading", { name: "Hand over groups" })).toBeVisible();
  await admin.getByLabel(new RegExp(`Judo ${id}`)).check();
  await admin.getByLabel(`Last day of Olga Alt${id}`).fill("2030-06-30");
  await expect(admin.getByLabel(`First day of Nils Neu${id}`)).toHaveValue("2030-07-01");
  await admin.getByRole("button", { name: "Hand over groups" }).click();
  // the step stays open although it is done now
  await expect(admin.getByText("Saved.", { exact: true })).toBeVisible();
  await expect(admin.getByText("No group left to hand over.")).toBeVisible();
  await expect(admin.getByText(`Leads: Judo ${id} (until 30 June 2030)`)).toBeVisible();
  // ticked again, the days can be corrected
  await admin.getByLabel(new RegExp(`Judo ${id}`)).check();
  await expect(admin.getByLabel(`Last day of Olga Alt${id}`)).toHaveValue("2030-06-30");
  interface Row { group_id: number; role: string; since: string; until: string | null }
  const rows = async (who: number) => (await api<{ groups: Row[] }>("GET", `/members/${who}`)).groups.filter((g) => g.group_id === group.id);
  expect((await rows(old.id)).map((g) => [g.role, g.until])).toEqual([["coach", "2030-06-30"]]);
  expect((await rows(next.id)).map((g) => [g.role, g.since])).toEqual([["coach", "2030-07-01"]]);

  await admin.getByRole("navigation", { name: "Steps" }).getByRole("link", { name: /Tell the group/ }).click();
  await admin.getByRole("button", { name: "Go on without saving" }).click();
  await admin.getByRole("link", { name: "Write a message" }).click();
  const back = admin.getByRole("link", { name: "Back to: Change of coach" });
  await expect(back).toBeVisible();
  await back.click();
  await expect(admin.getByRole("heading", { name: "Tell the group" })).toBeVisible();
  await expect(back).toBeHidden();
});

test("input not saved is asked about before the step is left", async ({ admin, api }) => {
  const guide = await api<Guide>("POST", "/guides", { kind: "setup" });
  await admin.goto(`/admin/guides/${guide.id}?step=look`);
  const name = admin.getByLabel("Club name", { exact: false }).first();
  await name.fill("Not saved");
  await admin.getByRole("navigation", { name: "Steps" }).getByRole("link", { name: /Members/ }).click();
  await expect(admin.getByText("Something in this step is not saved yet.")).toBeVisible();
  await admin.getByRole("button", { name: "Stay here" }).press("Enter");
  await expect(admin.getByRole("navigation", { name: "Steps" }).getByRole("link", { name: /Members/ })).toBeFocused();
  await expect(name).toHaveValue("Not saved");
  // a reload asks too (the browser's own question)
  expect(await admin.evaluate(() => !window.dispatchEvent(new Event("beforeunload", { cancelable: true })))).toBe(true);
  await admin.getByRole("navigation", { name: "Steps" }).getByRole("link", { name: /Members/ }).click();
  await admin.getByRole("button", { name: "Go on without saving" }).click();
  await expect(admin.getByRole("heading", { name: "Members", exact: true })).toBeVisible();
});

test("input not saved survives a tick, and the back button goes back after the question", async ({ admin, api }) => {
  const guide = await api<Guide>("POST", "/guides", { kind: "setup" });
  await api("PATCH", `/guides/${guide.id}/steps/look`, { state: "done" });
  await admin.goto(`/admin/guides/${guide.id}?step=file`);
  // choosing the language of the prompt saves nothing and loses nothing
  await admin.getByLabel("Language of the prompt").selectOption("de");
  const steps = admin.getByRole("navigation", { name: "Steps" });
  await steps.getByRole("link", { name: /Name and look/ }).click();
  await expect(admin.getByRole("heading", { name: "Name and look" })).toBeVisible();
  await admin.getByLabel("Club name", { exact: false }).first().fill("Not saved");
  await admin.getByRole("button", { name: "Take back" }).click();
  await expect(admin.getByRole("button", { name: "Take back" })).toHaveCount(0);
  const later = admin.getByRole("link", { name: "Do later" }).or(admin.getByRole("link", { name: "Next", exact: true }));
  await later.click();
  await expect(admin.getByText("Something in this step is not saved yet.")).toBeVisible();
  await admin.getByRole("button", { name: "Stay here" }).press("Enter");
  await expect(later).toBeFocused(); // also when a link below the step asked
  await admin.goBack();
  await admin.getByRole("button", { name: "Go on without saving" }).click();
  await expect(admin.getByRole("heading", { name: "Set-up file", level: 2 }).first()).toBeVisible();
  await admin.goForward(); // back went back, it did not add a page
  await expect(admin.getByRole("heading", { name: "Name and look" })).toBeVisible();
  // signing out is not held up by it
  await admin.getByLabel("Club name", { exact: false }).first().fill("Not saved");
  await admin.route("**/api/v1/auth/logout", (route) => route.fulfill({ json: { ok: true } })); // the session is shared by the tests
  await admin.getByRole("button", { name: "Sign out" }).click();
  await expect(admin).toHaveURL(/login/);
});

test("a handover is corrected with the days that were entered, other days one after another", async ({ admin, api }) => {
  const id = stamp();
  const [old, next] = [await person(api, "Olga", `Alt${id}`), await person(api, "Nils", `Neu${id}`)];
  const [a, b] = [await groupLedBy(api, `Aikido ${id}`), await groupLedBy(api, `Boxen ${id}`)];
  await api("PATCH", `/members/${old.id}`, { groups: [a, b].map((g) => ({ group_id: g.id, role: "coach", since: "2024-01-01" })) });
  const guide = await api<Guide>("POST", "/guides", { kind: "coach_change", leaving: [old.id], joining: [next.id] });
  await admin.goto(`/admin/guides/${guide.id}?step=handover`);
  const last = admin.getByLabel(`Last day of Olga Alt${id}`);
  const first = admin.getByLabel(`First day of Nils Neu${id}`);
  await expect(last).toBeVisible();
  const today = await last.inputValue();
  const tomorrow = await first.inputValue();
  await api("POST", `/guides/${guide.id}/groups`, { groups: [{ group_id: a.id }], last_day: day(5), first_day: tomorrow });
  await admin.reload();
  const [aikido, boxen] = [admin.getByLabel(new RegExp(`Aikido ${id} \\(`)), admin.getByLabel(new RegExp(`Boxen ${id} \\(`))];
  await expect(last).toHaveValue(today);
  await boxen.check();
  await aikido.check();
  await expect(last).toHaveValue(day(5));
  await expect(first).toHaveValue(tomorrow);
  await expect(boxen).not.toBeChecked();
});

test("another form's save keeps the question about what is typed in the first one", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { fees: true });
  const guide = await api<Guide>("POST", "/guides", { kind: "setup" });
  await admin.goto(`/admin/guides/${guide.id}?step=structure`);
  const [department, group] = [`Bereich ${stamp()}`, `Gruppe ${stamp()}`];
  const first = admin.getByPlaceholder("New department …");
  const second = admin.getByPlaceholder("New group …").last();
  await first.fill(department);
  await second.fill(group);
  await second.press("Enter");
  await expect(admin.getByText(group, { exact: true }).first()).toBeVisible();
  await expect(first).toHaveValue(department);
  const on = admin.getByRole("link", { name: "Do later" });
  await on.or(admin.getByRole("link", { name: "Next", exact: true })).click();
  await expect(admin.getByText("Something in this step is not saved yet.")).toBeVisible();
  await admin.getByRole("button", { name: "Stay here" }).click();
  await first.press("Enter");
  await expect(admin.getByText(department, { exact: true }).first()).toBeVisible();
  // now everything is saved: no question
  await on.or(admin.getByRole("link", { name: "Next", exact: true })).click();
  await expect(admin.getByRole("heading", { name: "Members", exact: true })).toBeVisible();
});

test("what is saved, or typed only for a test, is not asked about; gaps in the imprint are", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { fees: true, messages: true });
  const guide = await api<Guide>("POST", "/guides", { kind: "setup" });
  const steps = admin.getByRole("navigation", { name: "Steps" });
  await admin.goto(`/admin/guides/${guide.id}?step=fees`);
  // the field and the button stand in different cards of one form
  await admin.getByLabel("Days to pay").or(admin.locator('.tools input[type="number"][max="365"]')).first().fill("21");
  await admin.locator(".tools form").first().getByRole("button", { name: "Save", exact: true }).click();
  await expect(admin.getByText("Saved.", { exact: true }).first()).toBeVisible();
  await steps.getByRole("link", { name: /E-mail/ }).click();
  await expect(admin.getByRole("heading", { name: "E-mail", exact: true, level: 2 }).first()).toBeVisible();
  await admin.locator("form.test input").fill("somebody@example.org");
  await steps.getByRole("link", { name: /Imprint/ }).click();
  await expect(admin.getByRole("heading", { name: "Imprint and privacy" })).toBeVisible();
  await admin.getByRole("link", { name: "Imprint and terms" }).click();
  const imprint = admin.locator("section.card", { hasText: "Imprint" }).last();
  await imprint.getByRole("button", { name: /template/i }).click();
  await imprint.getByRole("button", { name: /^Publish/ }).click();
  await expect(admin.getByText("Gaps of the template in square brackets are still in the text.")).toBeVisible();
  await admin.getByRole("alertdialog").getByRole("button", { name: "Cancel" }).click();
});

test("after the first account the first set-up opens by itself", async ({ page, problems, baseURL }) => {
  void problems;
  await page.route("**/api/v1/auth/setup", async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { needs_setup: true } });
    // the server of the tests has its administrator already: signs in instead of creating one
    const answer = await page.request.post(`${baseURL}/api/v1/auth/login`, { data: ADMIN });
    return route.fulfill({ response: answer });
  });
  await page.goto("/admin/login");
  await page.getByLabel("Username").fill("first");
  await page.getByLabel("Name", { exact: true }).fill("First");
  await page.getByLabel(/^Password/).fill("long enough 123");
  await page.getByLabel("Repeat password").fill("long enough 123");
  await page.locator("form button[type=submit]").click();
  await expect(page.getByRole("heading", { name: "First set-up" })).toBeVisible();
});

test("a change of the board: people changed on the way, ticks taken back, deleting asks", async ({ admin, api }) => {
  const id = stamp();
  const old = await person(api, "Berta", `Alt${id}`);
  await person(api, "Ben", `Neu${id}`);
  const guide = await api<Guide>("POST", "/guides", { kind: "board_change", leaving: [old.id], joining: [] });
  await admin.goto(`/admin/guides/${guide.id}`);
  await admin.getByRole("button", { name: "Change people" }).click();
  const joining = admin.getByRole("region", { name: "Who joins the board?" });
  await joining.getByLabel("Search members").fill(`Neu${id}`);
  await joining.getByRole("option").first().click();
  await admin.getByRole("button", { name: "Save", exact: true }).click();
  await expect(admin.getByText(`Berta Alt${id} → Ben Neu${id}`)).toBeVisible();
  await admin.goto(`/admin/guides/${guide.id}?step=register`);
  await expect(admin.getByText(/usually by a notary/)).toBeVisible();
  await admin.getByRole("button", { name: "Done, next" }).click();
  await expect(admin.getByRole("heading", { name: "Accounts and roles" })).toBeVisible();
  await admin.goBack();
  await expect(admin.getByText(/^Ticked off on/)).toBeVisible();
  await admin.getByRole("button", { name: "Take back" }).click();
  await expect(admin.getByRole("button", { name: "Done, next" })).toBeVisible();
  await admin.getByRole("link", { name: "All procedures" }).click();
  const row = admin.locator("li", { hasText: `Berta Alt${id}` });
  await row.getByRole("button", { name: "Delete" }).click();
  await admin.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(row).toHaveCount(0);
});

test("every step of every procedure at three sizes", async ({ admin, api }) => {
  test.setTimeout(180_000);
  await api("PATCH", "/club/modules", Object.fromEntries(Object.keys(before).map((key) => [key, true])));
  const id = stamp();
  const long = "Donaudampfschifffahrtsverein";
  const [old, next] = [await person(api, "Olga", `${long}${id}`), await person(api, "Nils", `${long}${id}`)];
  await groupLedBy(api, `Eltern-Kind-${long} ${id}`, old.id);
  await api("POST", "/admin-users", { login: `kassenwartin-${id}`, name: "Annegret Kassenwartin", email: `kassenwartin-${id}@example.org`, password: ADMIN.password, roles: ["treasurer", "members"] });
  const found: string[] = [];
  for (const [kind, leaving, joining] of [["setup", [], []], ["coach_new", [], [next.id]], ["coach_change", [old.id], [next.id]], ["board_change", [old.id], [next.id]]] as const) {
    const guide = await api<Guide>("POST", "/guides", { kind, leaving, joining });
    for (const step of [...guide.steps.map((s) => s.key), "end"]) {
      await admin.goto(`/admin/guides/${guide.id}?step=${step}`);
      await expect(admin.locator(".content.stack h2").first()).toBeVisible();
      await admin.waitForLoadState("networkidle");
      found.push(...(await faultsAtSizes(admin, `${kind} ${step}`)));
    }
  }
  expect(found).toEqual([]);
});
