// All documents, decrypted, as a zip (Settings › Backup › Unencrypted downloads).
import { readFileSync } from "node:fs";

import { DESKTOP, expect, expectNoOverflow, PHONE, test } from "./fixtures";

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`take out all documents (${label})`, async ({ admin, api }) => {
    await api("PATCH", "/club/modules", { homepage: true });
    const picture = await admin.evaluate(() => {
      const c = document.createElement("canvas");
      c.width = c.height = 40;
      c.getContext("2d")?.fillRect(0, 0, 20, 20);
      return c.toDataURL("image/jpeg");
    });
    await api("POST", "/homepage/photos", { large: picture, caption: `Fest ${label}` });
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
}
