// Texts with formatting, pictures and files: a date with photos and attachments, a message with a picture and a PDF.
import type { Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

/** A real JPEG, drawn by the browser. */
async function jpeg(page: Page, text: string): Promise<Buffer> {
  const url = await page.evaluate((label) => {
    const canvas = Object.assign(document.createElement("canvas"), { width: 1200, height: 700 });
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no canvas");
    ctx.fillStyle = "#2f7d4f";
    ctx.fillRect(0, 0, 1200, 700);
    ctx.fillStyle = "#ffffff";
    ctx.font = "120px sans-serif";
    ctx.fillText(label, 120, 380);
    return canvas.toDataURL("image/jpeg");
  }, text);
  return Buffer.from(url.split(",")[1] ?? "", "base64");
}
const pdf = async (page: Page, name: string) => ({ name, mimeType: "application/pdf", buffer: await page.pdf() });
const TABLE = "| When | What |\n|---|---|\n| 10:00 | **Tournament** |\n| 18:00 | Barbecue |";

for (const [label, size] of [["desktop", DESKTOP], ["phone", PHONE]] as const) {
  test(`a date with a table, a photo and several attachments (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { homepage: true });
    const title = `Sommerfest ${label} ${Date.now()}`;
    const pages = await api<{ items: { id: number; kind: string }[] }>("GET", "/homepage/pages");
    for (const old of pages.items.filter((p) => p.kind === "calendar")) await api("DELETE", `/homepage/pages/${old.id}`); // there is one only
    const calendar = await api<{ id: number; updated_at: string }>("POST", "/homepage/pages", { kind: "calendar", title: `Termine ${label}` });
    await api("POST", "/homepage/status", { kind: "page", id: calendar.id, status: "published", updated_at: calendar.updated_at });
    await admin.setViewportSize(size);
    await admin.goto("/admin/homepage/calendar");
    const photo = await jpeg(admin, "Halle");
    await admin.getByRole("button", { name: "New date" }).click();
    const form = admin.locator("form.card");
    await form.getByLabel("Title").fill(title);
    await form.getByLabel("Description", { exact: true }).fill(`Come along!\n\n${TABLE}`);
    // chosen before the first save: they follow it
    await form.locator("fieldset", { hasText: "Attachments" }).locator("input[type=file]").setInputFiles([await pdf(admin, "Invitation.pdf"), await pdf(admin, "Entry form.pdf")]);
    await expect(form.getByText("uploaded when you save")).toHaveCount(2);
    await form.getByRole("button", { name: "Save", exact: true }).click();
    await expect(form.getByRole("link", { name: "invitation.pdf" })).toBeVisible();
    await expect(form.getByRole("link", { name: "entry-form.pdf" })).toBeVisible();
    // a photo goes into the text at once, without losing what is being written
    await form.getByLabel("Place").fill("Club house");
    await form.locator(".photos").getByLabel("Nobody on it").first().check();
    await form.locator(".photos input[type=file]").setInputFiles({ name: "halle.jpg", mimeType: "image/jpeg", buffer: photo });
    await expect(form.getByLabel("Description", { exact: true })).toHaveValue(/!\[\]\(photo:\d+\)/);
    await expect(form.getByLabel("Place")).toHaveValue("Club house");
    await form.getByRole("button", { name: "Preview" }).click();
    await expect(form.locator(".md-preview table")).toBeVisible();
    await expect(form.locator(".md-preview img")).toHaveJSProperty("complete", true);
    await expectNoOverflow(admin, "the form of a date");
    await form.screenshot({ path: test.info().outputPath(`date-form-${label}.png`) });
    await form.getByRole("button", { name: "Save and publish" }).click();
    await expect(form.getByText("Shown on the website.")).toBeVisible();
    const path = await form.getByRole("link", { name: "View" }).getAttribute("href");
    await admin.goto(path ?? "");
    const shown = admin.locator("article.event");
    await expect(shown.locator("table")).toBeVisible();
    await expect(shown.getByRole("link", { name: /\.pdf/ })).toHaveCount(2);
    await expect.poll(() => shown.locator(".prose img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await expectNoOverflow(admin, "the date on the website");
    await admin.screenshot({ path: test.info().outputPath(`date-${label}.png`), fullPage: true });
    await admin.goto("/admin/homepage/calendar");
    await admin.getByRole("button", { name: title }).click();
    await form.locator(".row", { hasText: "entry-form.pdf" }).getByRole("button", { name: "Remove" }).click();
    await form.locator(".confirm-box").getByRole("button", { name: "Remove" }).click();
    await expect(form.getByRole("link", { name: "entry-form.pdf" })).toHaveCount(0);
    await api("PATCH", "/club/modules", { homepage: false });
  });

  test(`a message with a picture in its text and a PDF (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { messages: true });
    await api("PATCH", "/messages/settings", { smtp_host: "127.0.0.1", smtp_port: 1, smtp_security: "none", sender_address: "club@example.org" });
    await api("POST", "/members", { first_name: "Mia", last_name: `Bild${Date.now()}`, joined_on: "2020-01-01", email: "mia@example.org" });
    await admin.setViewportSize(size);
    await admin.goto("/admin/messages/new");
    const picture = await jpeg(admin, "Plan");
    await admin.getByLabel("Whole club").check();
    await admin.getByLabel("Subject").fill("Summer party");
    const text = admin.getByLabel("Text", { exact: true });
    await text.fill(`**See you there!**\n\n${TABLE}`);
    await admin.locator("fieldset", { hasText: "Pictures and files" }).locator("input[type=file]").setInputFiles([{ name: "Way there.jpg", mimeType: "image/jpeg", buffer: picture }, await pdf(admin, "Form.pdf")]);
    await expect(text).toHaveValue(/!\[Way there\]\(picture:1\)/);
    await expect(admin.getByText("Form.pdf · attached")).toBeVisible();
    await admin.getByRole("button", { name: "Visual" }).click();
    await expect.poll(() => admin.locator(".md-visual img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await admin.getByRole("button", { name: "Preview", exact: true }).click();
    await expect.poll(() => admin.locator(".md-preview img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await expectNoOverflow(admin, "the message");
    await admin.screenshot({ path: test.info().outputPath(`message-${label}.png`), fullPage: true });
    await admin.getByRole("button", { name: "Text", exact: true }).click();
    await admin.getByRole("button", { name: "Show recipients" }).click();
    await admin.getByRole("button", { name: "Send", exact: true }).click();
    await admin.locator(".confirm-box").getByRole("button", { name: "Send" }).click();
    await expect(admin).toHaveURL(/\/admin\/messages\/sent\/\d+$/);
    await expect(admin.locator(".prose table")).toBeVisible();
    await expect.poll(() => admin.locator(".prose img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await expect(admin.getByRole("link", { name: "form.pdf" })).toBeVisible();
    await expectNoOverflow(admin, "the sent message");
    await admin.screenshot({ path: test.info().outputPath(`sent-${label}.png`), fullPage: true });
  });
}

for (const [label, size] of [["desktop", DESKTOP], ["phone", PHONE]] as const) {
  test(`an agenda with a table and a picture, minutes with a list (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { assembly: true });
    const { items: bodies } = await api<{ items: { id: number }[] }>("GET", "/assembly/bodies");
    const body = bodies[0] ?? (await api<{ id: number }>("POST", "/assembly/bodies", { name: "General assembly", kind: "general" }));
    const day = new Date().toLocaleDateString("sv");
    const meeting = await api<{ id: number }>("POST", "/assembly/meetings", { body_id: body.id, title: `Formatted ${label}`, day, start_time: "19:00", place: "Club house" });
    await admin.setViewportSize(size);
    await admin.goto(`/admin/assembly?meeting=${meeting.id}&part=prepare`);
    const photo = await jpeg(admin, "Halle");
    await admin.getByRole("button", { name: "Add an item" }).click();
    const form = admin.locator("form.inline-box");
    await form.getByLabel("Item", { exact: true }).fill("New floor");
    const text = form.getByLabel("Text (for the invitation)", { exact: true });
    await text.fill(`**Costs**\n\n${TABLE}`);
    await form.locator("input[type=file]").setInputFiles({ name: "hall.jpg", mimeType: "image/jpeg", buffer: photo });
    await expect(text).toHaveValue(/!\[hall\]\(picture:\d+\)/);
    await expect(form.getByLabel("Item", { exact: true })).toHaveValue("New floor"); // nothing typed is lost
    await form.getByRole("button", { name: "Preview" }).click();
    await expect(form.locator(".md-preview table")).toBeVisible();
    await expect.poll(() => form.locator(".md-preview img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await expectNoOverflow(admin, "the form of an agenda item");
    await form.screenshot({ path: test.info().outputPath(`agenda-form-${label}.png`) });
    await form.getByRole("button", { name: "Save", exact: true }).click();
    const agenda = admin.locator(".agenda");
    await expect(agenda.locator(".prose table")).toBeVisible();
    await expect.poll(() => agenda.locator(".prose img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(100);
    await expectNoOverflow(admin, "the agenda");
    await admin.screenshot({ path: test.info().outputPath(`agenda-${label}.png`), fullPage: true });

    await api("POST", `/assembly/meetings/${meeting.id}/open`);
    await admin.goto(`/admin/assembly?meeting=${meeting.id}&part=minutes`);
    await admin.getByLabel("Notes", { exact: true }).fill("- first\n- *second*");
    await admin.getByRole("button", { name: "Save", exact: true }).click();
    await expect(admin.getByText("Saved", { exact: false }).first()).toBeVisible();
    await expect(admin.getByText(/tables with \|\. “Visual” is easier/)).toHaveCount(1); // whole, and once for all texts
    await expectNoOverflow(admin, "the minutes");
    await admin.screenshot({ path: test.info().outputPath(`minutes-${label}.png`), fullPage: true });
    const [file] = await Promise.all([admin.waitForEvent("download"), admin.getByRole("button", { name: "Draft" }).click()]);
    await file.saveAs(test.info().outputPath(`minutes-${label}.pdf`));
  });
}

test("the club's own text with formatting: placeholders stay whole in the visual editor", async ({ admin, api }) => {
  await admin.goto("/admin/settings/texts");
  await admin.getByRole("combobox", { name: "Text", exact: true }).selectOption("own_invite_consent");
  const text = admin.locator(".md-editor textarea");
  await text.fill("**Hello {first_name}**, until {valid_until}: {link}\n\n- one");
  await admin.getByRole("button", { name: "Visual" }).click();
  const visual = admin.locator(".visual");
  await expect(visual.locator("strong")).toHaveText("Hello {first_name}");
  await visual.locator("li").click();
  await admin.keyboard.press("End");
  await admin.getByRole("button", { name: "{club}" }).click();
  await admin.getByRole("button", { name: "Text", exact: true }).click();
  await expect(text).toHaveValue(/^\*\*Hello \{first_name\}\*\*, until \{valid_until\}: \{link\}\n\n- one\{club\}\s*$/);
  await admin.getByRole("button", { name: "Preview" }).click();
  await expect(admin.locator(".md-preview li")).toContainText("one");
  await expect(admin.locator(".md-preview")).not.toContainText("{");
  await admin.screenshot({ path: test.info().outputPath("own-text.png"), fullPage: true });
  await admin.getByRole("button", { name: "Save", exact: true }).click();
  await expect(admin.getByRole("button", { name: "Default", exact: false })).toBeVisible();
  await api("PATCH", "/club/texts", { texts: { own_invite_consent: { en: "" } } });
});
