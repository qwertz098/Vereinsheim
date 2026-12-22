// Payment requests by WhatsApp from one's own phone: prepared on the fee run's page, each person with their own text,
// ticked off in the message; a reminder the same way. WhatsApp itself is never opened.
import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

const isoDay = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

test("payment requests by WhatsApp: prepare, open each person's own text, tick off, remind", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { messages: true });
  const rates = await api<{ items: unknown[] }>("GET", "/fees/rates");
  if (!rates.items.length) await api("POST", "/fees/rates", { amount_cents: 6000, valid_from: "2020-01-01" });
  const last = `Zapp${Date.now()}`;
  // the demo range of Ofcom: nobody's number
  const wanda = await api<{ id: number }>("POST", "/members", { first_name: "Wanda", last_name: last, joined_on: "2018-01-01",
    phone: "+44 7700 900123", whatsapp_on: "2025-01-01" });
  await api("PATCH", `/members/${wanda.id}/fee`, { payment_method: "transfer" });
  // a further claim asked for at once makes a run of its own (kind "extra"), whatever runs other tests left
  await api("PATCH", "/fees/settings", { creditor_name: "TSV Beispiel", creditor_iban: "DE02120300000000202051" });
  const claim = await api<{ id: number }>("POST", "/payments/further", { member_id: wanda.id, amount_cents: 1250, note: "Trikot" });
  const run = await api<{ run_id: number }>("POST", "/payments/further/request", { ids: [claim.id], due_on: isoDay(14) });
  await admin.setViewportSize(DESKTOP);
  await admin.goto(`/admin/fees/runs?run=${run.run_id}`);
  await admin.getByRole("button", { name: "Send by e-mail or WhatsApp …" }).click();
  await expect(admin.getByText("WhatsApp +447700900123")).toBeVisible();
  await admin.getByRole("button", { name: "Prepare WhatsApp for the 1 payer who has none yet" }).click();
  await admin.getByRole("alertdialog").getByRole("button", { name: "Prepare WhatsApp for the 1 payer who has none yet" }).click();
  await expect(admin.getByText("1 WhatsApp message is ready to send from your phone.")).toBeVisible();
  await admin.setViewportSize(PHONE);
  await expect.poll(() => admin.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(PHONE.width); // laid out anew
  await expectNoOverflow(admin, "the payment requests (phone)");
  await admin.getByRole("link", { name: "Follow under Messages" }).click();
  const row = admin.locator(".hand > li", { hasText: last });
  const href = (await row.getByRole("link", { name: /^Open WhatsApp/ }).getAttribute("href")) ?? "";
  const link = new URL(href);
  expect(link.origin + link.pathname).toBe("https://wa.me/447700900123");
  const text = link.searchParams.get("text") ?? "";
  expect(text).toContain("€12.50");
  expect(text).toContain("DE02 1203 0000 0000 2020 51");
  expect(text).toMatch(/Reference: RF\d\d/);
  await row.getByText("Show text").click();
  await expect(row.getByText(/Reference: RF/)).toBeVisible();
  await expect(admin.getByRole("button", { name: /^Copy text/ })).toHaveCount(0); // no text for everyone
  await expectNoOverflow(admin, "the list to send by hand (phone)");
  await row.getByRole("checkbox").check();
  await expect(row).toContainText("sent by hand");
  // the reminder: made from the open items, counts once ticked off
  await admin.setViewportSize(DESKTOP);
  await admin.goto(`/admin/fees/open`);
  await admin.getByRole("searchbox").fill(last);
  await admin.locator("tr", { hasText: last }).getByRole("checkbox").check();
  await admin.locator("select", { has: admin.locator("option[value=whatsapp]") }).selectOption({ label: "by WhatsApp" });
  await admin.getByRole("button", { name: "Remind 1 payer" }).click();
  await admin.getByRole("alertdialog").getByRole("button", { name: "Remind 1 payer" }).click();
  await admin.getByRole("link", { name: "Follow under Messages" }).click();
  await expect(admin.locator(".hand > li", { hasText: last }).getByRole("link", { name: /^Open WhatsApp/ })).toHaveAttribute("href", /Payment%20reminder/);
});
