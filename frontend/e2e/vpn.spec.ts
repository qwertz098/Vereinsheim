// Settings › VPN: the page with the VPN's container played by the test (its state file). The real container and a real
// tunnel: scripts/smoke-vpn.sh; what the server answers: backend/tests/test_vpn.py.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, expectNoOverflow, PHONE, test } from "./fixtures";

const file = (...name: string[]) => join(process.env.E2E_VPN_DIR as string, ...name);
/** What vpn/run.sh does every few seconds: take the file in, say so, and when each key was last here. */
function container(seen: string[] = []): void {
  const conf = readFileSync(file("config", "wg0.conf"));
  const now = Math.floor(Date.now() / 1000);
  writeFileSync(file("state", "status"), [`at ${now}`, `conf ${createHash("sha256").update(conf).digest("hex")}`, ...seen.map((key) => `peer ${key} ${now}`)].join("\n"));
}
const peers = () => [...readFileSync(file("config", "wg0.conf"), "utf8").matchAll(/^PublicKey = (\S+)$/gm)].map((m) => m[1]);

test("VPN: invite with a QR code, see it connect, block and delete", async ({ admin }) => {
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/settings/vpn");
  await expect(admin.getByRole("alert")).toContainText("container does not answer");
  await expect(admin.getByText("Nobody has an access yet.")).toBeVisible();

  const name = `Anna's phone ${"x".repeat(60)}`;
  await admin.getByLabel("Device", { exact: true }).fill(name);
  await admin.getByRole("button", { name: "Make QR code" }).click();
  const code = admin.getByRole("img", { name: "QR code with the WireGuard access" });
  await expect(code).toBeInViewport();
  expect(await code.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(300);
  await expect(admin.getByText("https://verein.example.org:8443/admin")).toBeVisible();
  await expectNoOverflow(admin, "Settings › VPN with a QR code");
  const saving = admin.waitForEvent("download");
  await admin.getByRole("button", { name: "Save as file" }).click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toMatch(/^[a-z0-9-]{1,15}\.conf$/);
  expect(readFileSync(await saved.path(), "utf8")).toContain("Endpoint = verein.example.org:51820");

  container(peers()); // the phone has connected: the page notices by itself, at the latest at its next look
  await admin.reload(); // … and the code is gone with the page
  await expect(code).toHaveCount(0);
  await expect(admin.getByText("The VPN is running. Devices reach it at verein.example.org:51820.")).toBeVisible();

  // a new code: the page waits for the device and says when it is there
  const row = admin.getByRole("row").filter({ hasText: name });
  await row.getByRole("button", { name: "New QR code" }).click();
  await row.getByRole("alertdialog").getByRole("button", { name: "New QR code" }).click();
  await expect(code).toBeVisible();
  await expect(admin.getByText("The last change is taking effect …")).toHaveCount(1);
  container(peers());
  await expect(admin.getByText("Connected: the access works.")).toBeVisible();
  await admin.getByRole("button", { name: "Done" }).click();
  await expect(code).toHaveCount(0);

  await row.getByRole("button", { name: "Block" }).click();
  await expect(row.getByRole("alertdialog")).toContainText("you lose the connection yourself");
  await expectNoOverflow(admin, "Settings › VPN, asking before blocking");
  expect(peers()).toHaveLength(1); // nothing happened yet
  await row.getByRole("alertdialog").getByRole("button", { name: "Block" }).click();
  await expect(row.getByRole("button", { name: "Let in again" })).toBeVisible();
  expect(peers()).toHaveLength(0);
  await row.getByRole("button", { name: "Let in again" }).click();
  await expect(row.getByRole("button", { name: "Block" })).toBeVisible();
  expect(peers()).toHaveLength(1);

  await row.getByRole("button", { name: "Delete" }).click();
  await row.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(admin.getByText("Nobody has an access yet.")).toBeVisible();
  expect(peers()).toHaveLength(0);
});

test("VPN: a server without it says how to switch it on", async ({ admin }) => {
  await admin.route("**/api/v1/vpn", (route) =>
    route.fulfill({ json: { set_up: false, running: false, in_effect: false, endpoint: "", local_only: true, admin_url: "", devices: [] } }));
  await admin.goto("/admin/settings/vpn");
  await expect(admin.getByText("compose.vpn.yaml")).toBeVisible();
  await expect(admin.getByRole("button", { name: "Make QR code" })).toHaveCount(0);
});

test("VPN: the first access gets its account", async ({ admin }) => {
  const device = { id: 1, name: "Anna's phone", user_id: null as number | null, user_name: "", blocked: false, account_disabled: false, account_without_role: false, last_seen_at: null, created_at: "2026-12-22T10:00:00+00:00" };
  await admin.route("**/api/v1/vpn", (route) =>
    route.fulfill({ json: { set_up: true, running: true, in_effect: true, endpoint: "verein.example.org:51820", local_only: false, admin_url: "", devices: [device] } }));
  await admin.route("**/api/v1/vpn/devices/1", (route) => {
    Object.assign(device, { user_id: route.request().postDataJSON().user_id, user_name: "Anna" });
    return route.fulfill({ json: { ok: true } });
  });
  await admin.setViewportSize(PHONE);
  await admin.goto("/admin/settings/vpn");
  await expect(admin.getByText("An access has no account yet.")).toBeVisible();
  await expectNoOverflow(admin, "Settings › VPN, an access without account");
  await admin.getByLabel("Account for “Anna's phone”").selectOption({ index: 1 });
  await expect(admin.locator("td").getByText("Anna", { exact: true })).toBeVisible();
  await expect(admin.getByText("An access has no account yet.")).toHaveCount(0);
});
