// All documents, decrypted, as a zip (Settings › Backup › Unencrypted downloads).
import { readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

const picture = (page: Page) =>
  page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = c.height = 40;
    c.getContext("2d")?.fillRect(0, 0, 20, 20);
    return c.toDataURL("image/jpeg");
  });

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`take out all documents (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { homepage: true });
    await api("POST", "/homepage/photos", { large: await picture(admin), caption: `Fest ${label}` });
    await admin.setViewportSize(size);
    await admin.goto("/admin/settings/backup");
    await admin.getByText("Unencrypted downloads").click();
    const button = admin.getByRole("button", { name: "Documents (zip)" });
    await expect(button).toBeDisabled(); // only after the tick
    await admin.getByLabel("I understand").check();
    await expectNoOverflow(admin, "the unencrypted downloads");
    await admin.locator("details.plain").screenshot({ path: test.info().outputPath(`documents-${label}.png`) });
    const [download] = await Promise.all([admin.waitForEvent("download"), button.click()]);
    expect(download.suggestedFilename()).toMatch(/^vereinsheim-.*-documents\.zip$/);
    const zip = readFileSync(await download.path());
    expect(zip.subarray(0, 2).toString()).toBe("PK");
    expect(zip.includes("index.csv")).toBe(true);
    expect(zip.includes(`Fest ${label}.jpg`)).toBe(true);
    await expect(admin.getByText("The documents are ready")).toBeVisible();
  });

  test(`switch the encryption of documents off and on (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { homepage: true });
    await api("POST", "/homepage/photos", { large: await picture(admin), caption: "Umzustellen" });
    await admin.setViewportSize(size);
    await admin.goto("/admin/settings/backup");
    const form = admin.locator("form", { hasText: "Documents on the server" });
    const keep = form.getByLabel("Keep documents encrypted");
    const save = form.getByRole("button", { name: "Save" });
    await expect(keep).toBeChecked();
    await expect(save).toBeDisabled();
    await keep.uncheck();
    await expect(form.getByText("Without encryption, anybody")).toBeVisible();
    await expectNoOverflow(admin, "the encryption switch");
    await form.screenshot({ path: test.info().outputPath(`encryption-${label}.png`) });
    await save.click();
    await expect(save).toBeDisabled();
    await expect(form.getByText("Files still to be converted")).toBeHidden({ timeout: 15000 });
    await admin.reload();
    await expect(keep).not.toBeChecked();
    await admin.getByText("Unencrypted downloads").click();
    await expect(admin.getByText("The documents in it are readable by anybody")).toBeVisible();
    await keep.check();
    await save.click();
    await expect(save).toBeDisabled();
    await admin.reload();
    await expect(keep).toBeChecked();
  });
}
