// A resting membership in a real browser: entered on the member's page, marked and found in the list, taken away
// again; on the desktop and on a phone.
import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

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
