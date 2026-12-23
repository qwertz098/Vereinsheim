// Released first (backend app/releases.py): the setting, a fee run and a message that wait for a release or a grace
// period, taken back, changed and released, and cancelling a run whose file may be at the bank.
import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString().slice(0, 10);
const OFF = { runs: "none", messages: "none", messages_from: 20, runs_minutes: 1440, messages_minutes: 60, other_person: false };

test("a fee run waits for its release and its grace period (phone and desktop)", async ({ admin, api }) => {
  await api("PATCH", "/fees/settings", { creditor_name: "TSV Musterstadt", creditor_iban: "DE02120300000000202051", creditor_id: "DE98ZZZ09999999999" });
  const rates = await api<{ items: unknown[] }>("GET", "/fees/rates");
  if (!rates.items.length) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  await api("POST", "/members", { first_name: "Rita", last_name: "Freigabe", joined_on: "2020-01-01",
    iban: "DE89370400440532013000", account_holder: "Rita Freigabe", mandate_signed_on: daysAgo(30) });
  try {
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/settings/releases");
    const card = admin.locator("section.card", { has: admin.getByRole("heading", { name: "Fee runs with direct debits" }) });
    await card.getByRole("radio", { name: /^Release and grace period/ }).check();
    await card.getByLabel("Grace period", { exact: true }).fill("2");
    await card.getByLabel("Unit").selectOption("days");
    await expectNoOverflow(admin, "the settings of releases");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    expect(await api("GET", "/releases/settings")).toMatchObject({ runs: "both", runs_minutes: 2880, messages: "none" });

    await admin.goto("/admin/fees/runs");
    await admin.getByLabel("A day in the period").fill("2022-01-01");
    await admin.getByRole("button", { name: "Make draft" }).click();
    await admin.getByRole("button", { name: "Submit for release" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Submit for release" }).click();
    const box = admin.locator('[data-test="release"]');
    await expect(box.getByText("This run waits for its release.")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Compute again" })).toHaveCount(0);
    await expect(admin.getByRole("button", { name: "Delete run" })).toHaveCount(0);
    await expectNoOverflow(admin, "a run that waits");
    // taken back it is a plain draft again
    await box.getByRole("button", { name: "Take back" }).click();
    await expect(admin.getByRole("button", { name: "Compute again" })).toBeVisible();
    await admin.setViewportSize(DESKTOP);
    await admin.getByRole("button", { name: "Submit for release" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Submit for release" }).click();
    await expect(admin.getByTitle(/1 fee run waits for release/).first()).toBeVisible(); // the menu says so
    await box.getByRole("button", { name: "Release" }).click();
    await expect(box.getByText(/begins|is made final/).first()).toBeVisible();
    await box.getByRole("alertdialog").getByRole("button", { name: "Release" }).click();
    await expect(box.getByText(/This run is made final on/)).toBeVisible();
    await expect(box.getByText(/Released by/)).toBeVisible();
    await box.getByRole("button", { name: "Take back" }).click();
    await expect(box).toHaveCount(0);

    // released without a grace period: final, and a downloaded file is asked about when the run is cancelled
    await api("PATCH", "/releases/settings", { runs: "approval" });
    await admin.reload();
    await admin.getByRole("link", { name: "01/01/2022 – 06/30/2022" }).first().click();
    await admin.getByRole("button", { name: "Submit for release" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Submit for release" }).click();
    await box.getByRole("button", { name: "Release" }).click();
    await box.getByRole("alertdialog").getByRole("button", { name: "Release" }).click();
    const file = admin.waitForEvent("download");
    await admin.getByRole("link", { name: "Download SEPA file" }).click();
    await file;
    await expect(admin.getByText(/downloaded on/)).toBeVisible();
    await admin.setViewportSize(PHONE);
    await admin.getByRole("button", { name: "Cancel run" }).click();
    await admin.getByLabel(/Reason for cancelling/).fill("wrong date");
    await admin.getByRole("button", { name: "Cancel run" }).click();
    const ask = admin.locator('[data-test="cancel-downloaded"]');
    await expect(ask).toContainText("collects a second time");
    await expectNoOverflow(admin, "cancelling a run whose file was downloaded");
    await ask.getByRole("checkbox").check();
    await admin.getByRole("button", { name: "Cancel run" }).click();
    await expect(admin.getByText("Cancelled: wrong date")).toBeVisible();
    await expect(admin.getByRole("link", { name: "Download SEPA file" })).toHaveCount(0);
    await admin.getByLabel("A day in the period").fill("2022-01-01");
    await admin.getByRole("button", { name: "Make draft" }).click();
    await expect(admin.locator('[data-test="cancelled-file"]')).toContainText("pay twice");
    await admin.getByRole("button", { name: "Delete run" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Delete run" }).click();
    await expect(admin.locator('[data-test="cancelled-file"]')).toHaveCount(0);
  } finally {
    await api("PATCH", "/releases/settings", OFF);
  }
});

test("a message waits, is changed, taken back and released (phone)", async ({ admin, api }) => {
  const stamp = Date.now();
  await api("PATCH", "/messages/settings", { smtp_host: "localhost", smtp_port: 1, smtp_security: "none", sender_address: "club@example.org" });
  await api("PATCH", "/releases/settings", { messages: "approval", messages_from: 1 });
  const m = await api<{ id: number }>("POST", "/members", { first_name: "Nora", last_name: `Warten${stamp}`, joined_on: "2020-01-01", email: `nora${stamp}@example.org` });
  const message = () => api<{ id: number }>("POST", "/messages", { audience: { kind: "members", ids: [m.id] }, route: "email", kind: "duty", subject: "Training", body: "No training on Monday." });
  try {
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/messages");
    await admin.getByRole("radio", { name: "Chosen members" }).check();
    await admin.getByRole("combobox").first().fill(`Warten${stamp}`);
    await admin.getByRole("option").first().click();
    await admin.getByLabel("Subject").fill("Summer party");
    await admin.getByLabel("Text", { exact: true }).fill("On Saturday.");
    await admin.getByRole("button", { name: "Show recipients" }).click();
    await expect(admin.locator('[data-test="waits"]')).toHaveText("It goes out once it is released.");
    await admin.getByRole("button", { name: "Submit" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Submit" }).click();
    const box = admin.locator('[data-test="release"]');
    await expect(box.getByText("This message waits for its release.")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Continue sending" })).toHaveCount(0);
    await admin.getByRole("button", { name: "Edit" }).click();
    await admin.getByLabel("Text", { exact: true }).fill("On Sunday.");
    await expectNoOverflow(admin, "changing a message that waits");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("On Sunday.")).toBeVisible();
    await box.getByRole("button", { name: "Take back" }).click();
    await expect(admin.getByText("not sent: taken back before it was sent")).toBeVisible();

    // released: it is sent (the mail server here does not answer, so it stops there)
    const second = await message();
    await admin.goto("/admin/messages/log");
    await expect(admin.getByText("waits for release").first()).toBeVisible();
    await expectNoOverflow(admin, "the log");
    await admin.goto(`/admin/messages/sent/${second.id}`);
    await box.getByRole("button", { name: "Release" }).click();
    await expect(box.getByText("Send this message to 1 recipient now?")).toBeVisible();
    await box.getByRole("alertdialog").getByRole("button", { name: "Release" }).click();
    await expect(box).toHaveCount(0);
    expect(await api("GET", `/messages/${second.id}`)).toMatchObject({ release: { state: "released" } });
  } finally {
    await api("PATCH", "/releases/settings", OFF);
    await api("PATCH", "/messages/settings", { smtp_host: "" });
  }
});
