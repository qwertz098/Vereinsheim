// E-mails that go out by themselves: the switches, asking for consents by e-mail, the confirmation of a cancellation.
// The mail server set up here does not answer: what is checked is the pages, the sending is tested in the backend.
import { expect, expectNoOverflow, PHONE, test, DESKTOP } from "./fixtures";

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft";

test("automatic e-mails: switched on, members asked by e-mail, a cancellation confirmed", async ({ admin, api }) => {
  const stamp = Date.now();
  const email = `${LONG.toLowerCase()}${stamp}@example.org`;
  await api("PATCH", "/messages/settings", { smtp_host: "" });
  await admin.goto("/admin/messages/settings");
  await expect(admin.getByText("No mail server is set up yet.")).toBeVisible();
  await api("PATCH", "/messages/settings", { smtp_host: "localhost", smtp_port: 1, smtp_security: "none", sender_address: "club@example.org" });
  await admin.reload();
  for (const name of ["Confirm sign-ups", "Ask about new texts", "Confirm cancellations"]) {
    await admin.getByRole("checkbox", { name }).check();
    await expect(admin.getByRole("checkbox", { name })).toBeChecked();
  }
  await expect(admin.getByText("No mail server is set up yet.")).toHaveCount(0);
  for (const size of [PHONE, DESKTOP]) {
    await admin.setViewportSize(size);
    // the menu needs a moment to change its form after resizing: wait until the width is settled
    await expect.poll(() => admin.evaluate(() => document.documentElement.scrollWidth - innerWidth), { message: "message settings" }).toBeLessThanOrEqual(0);
  }
  expect(await api("GET", "/messages/automatic")).toMatchObject({ join: true, consents: true, cancellation: true });

  await api("POST", "/consents/texts", { topic: "automail", content: { en: { title: "Newsletter", body: "…" } } });
  // a refused save: the box shows what holds
  await admin.route("**/messages/automatic", (r) => (r.request().method() === "PATCH" ? r.fulfill({ status: 403, json: { code: "forbidden", message: "refused" } }) : r.continue()));
  const joinBox = admin.getByRole("checkbox", { name: "Confirm sign-ups" });
  await joinBox.click();
  await expect(admin.getByRole("alert")).toBeVisible();
  await expect(joinBox).toBeChecked();
  await admin.unroute("**/messages/automatic");
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Mia", last_name: `Mail${stamp}`, joined_on: "2020-01-01", email });
  await admin.goto("/admin/consents");
  await admin.getByRole("button", { name: "Add text" }).click();
  await admin.getByRole("button", { name: "Publish", exact: true }).click();
  await expect(admin.getByText("is asked by e-mail, by the next night at the latest")).toBeVisible();
  await admin.reload();
  await expect(admin.getByRole("button", { name: "Ask by e-mail (0)" })).toBeDisabled();
  await admin.setViewportSize(PHONE); // before the clicks: the menu needs a moment to change to its phone form
  await admin.getByRole("checkbox", { name: `Mia Mail${stamp}` }).check();
  await admin.getByRole("button", { name: "Ask by e-mail (1)" }).click();
  await expectNoOverflow(admin, "consents, asking");
  await admin.getByRole("button", { name: "Send", exact: true }).click();
  await expect(admin.getByText("One e-mail is going out now")).toBeVisible();

  await admin.goto(`/admin/members/${m.id}`);
  await admin.getByRole("button", { name: "Enter cancellation" }).click();
  const box = admin.getByRole("checkbox", { name: `Confirmation by e-mail to Mia Mail${stamp}` });
  await expect(box).toBeChecked();
  await expectNoOverflow(admin, "entering a cancellation");
  await box.uncheck();
  await admin.getByRole("button", { name: "Save cancellation" }).click();
  await expect(admin.getByRole("button", { name: "Take the cancellation back" })).toBeVisible();
  const log = await api<{ items: { subject: string }[] }>("GET", "/messages");
  expect(log.items.map((x) => x.subject)).toEqual(expect.arrayContaining(["Question about the club's texts"]));
  expect(log.items.map((x) => x.subject)).not.toContain("Cancellation confirmed");

  // nobody to write to: the form says so
  const silent = await api<{ id: number }>("POST", "/members", { first_name: "Ohne", last_name: `Mail${stamp}`, joined_on: "2020-01-01" });
  await admin.goto(`/admin/members/${silent.id}`);
  await admin.getByRole("button", { name: "Enter cancellation" }).click();
  await expect(admin.getByText("No confirmation goes out by e-mail")).toBeVisible();

  // as other tests expect it: nothing goes out
  await api("PATCH", "/messages/automatic", { join: false, consents: false, cancellation: false });
  await api("PATCH", "/messages/settings", { smtp_host: "" });
  await api("DELETE", "/consents/texts/automail");
});
