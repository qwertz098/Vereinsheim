// The confirmation of a membership on request: as PDF and by e-mail on the member's page, and fetched by a member in the
// members' area. The mail server set up here does not answer: the sending is tested in the backend.
import { readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

import { DESKTOP, expect, expectNoOverflow, PHONE, sign, test, watch } from "./fixtures";

const LONG = "Wolfeschlegelsteinhausenbergerdorffvoralternwarengewissenhaft";

async function fetchPdf(page: Page): Promise<void> {
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download as PDF" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^membership-.*\.pdf$/);
  expect(readFileSync(await file.path()).subarray(0, 5).toString()).toBe("%PDF-");
}

test("the confirmation of a membership: PDF, e-mail, and in the members' area", async ({ admin, api, browser }) => {
  const stamp = Date.now();
  await api("PATCH", "/club/modules", { memberarea: true });
  await api("PATCH", "/messages/settings", { smtp_host: "" });
  const m = await api<{ id: number }>("POST", "/members", { first_name: LONG, last_name: `Beleg${stamp}`, birth_date: "1985-04-04",
    joined_on: "2020-01-01", email: `${LONG.toLowerCase()}${stamp}@example.org` });
  await admin.goto(`/admin/members/${m.id}`);
  await expect(admin.getByRole("heading", { name: "Confirmation of membership" })).toBeVisible();
  await fetchPdf(admin);
  // signed on screen: nothing goes out before somebody has signed
  await admin.getByRole("button", { name: "Sign here" }).click();
  await expect(admin.getByRole("button", { name: "Download as PDF" })).toBeDisabled();
  await sign(admin);
  await admin.getByLabel("Name under the signature").fill("Vera Vorstand");
  await fetchPdf(admin);
  await expect(admin.getByRole("button", { name: /^Send by e-mail to/ })).toHaveCount(0); // no mail server
  await api("PATCH", "/messages/settings", { smtp_host: "localhost", smtp_port: 1, smtp_security: "none", sender_address: "club@example.org" });
  await admin.setViewportSize(PHONE);
  await admin.reload();
  const send = admin.getByRole("button", { name: /^Send by e-mail to/ });
  await admin.getByRole("button", { name: "Sign here" }).click();
  await expect(send).toBeDisabled();
  await sign(admin);
  await admin.getByLabel("Name under the signature").fill("Vera Vorstand");
  await expectNoOverflow(admin, "signing on the phone");
  await send.click();
  await expect(admin.getByText("The confirmation is now on its way to")).toBeVisible();
  await expect(send).toBeDisabled(); // not twice by a second click
  await expectNoOverflow(admin, "the member with the confirmation");
  await admin.setViewportSize(DESKTOP);
  // a typed name is the name under it too; the pad is empty again at the next member
  const other = await api<{ id: number }>("POST", "/members", { first_name: "Otto", last_name: `Andere${stamp}`, joined_on: "2020-01-01" });
  await admin.getByRole("button", { name: "Without a signature" }).click();
  await admin.getByRole("button", { name: "Sign here" }).click();
  await admin.getByRole("button", { name: "Cannot draw? Type your name" }).click();
  await admin.getByLabel("Name under the signature").fill("");
  await admin.getByLabel("Your name, typed as signature").fill("Hans Zweiter");
  await admin.locator(".proof-sign input[type=checkbox]").check();
  await expect(admin.getByLabel("Name under the signature")).toHaveCount(0);
  await fetchPdf(admin);
  await admin.evaluate((id) => (window as unknown as { history: History }).history.pushState({}, "", `/admin/members/${id}`), other.id);
  await admin.evaluate(() => window.dispatchEvent(new PopStateEvent("popstate", { state: {} })));
  await expect(admin.getByRole("heading", { name: "Otto" })).toBeVisible();
  await expect(admin.getByRole("button", { name: "Sign here" })).toBeVisible();
  // somebody whose membership has not begun has none to confirm
  const next = await api<{ id: number }>("POST", "/members", { first_name: "Nele", last_name: `Bald${stamp}`, joined_on: "2099-01-01" });
  await admin.goto(`/admin/members/${next.id}`);
  await expect(admin.getByRole("heading", { name: "Nele" })).toBeVisible();
  await expect(admin.getByRole("heading", { name: "Confirmation of membership" })).toHaveCount(0);

  const link = await api<{ path: string }>("POST", "/memberarea/link", { key: `m${m.id}` });
  const context = await browser.newContext({ viewport: PHONE });
  const phone = await context.newPage();
  const problems: string[] = [];
  await watch(phone, problems);
  await phone.goto(link.path);
  await phone.getByRole("link", { name: "My data" }).click();
  await fetchPdf(phone);
  await expectNoOverflow(phone, "my data with the confirmation");
  // switched off by the club
  await admin.goto("/admin/memberarea/settings");
  await admin.getByRole("checkbox", { name: "Members may download the confirmation" }).uncheck();
  await admin.getByRole("button", { name: "Save" }).click();
  await expect(admin.getByText("Saved")).toBeVisible();
  await phone.reload();
  await expect(phone.getByText("Member since")).toBeVisible();
  await expect(phone.getByRole("button", { name: "Download as PDF" })).toHaveCount(0);
  await api("PATCH", "/memberarea/settings", { proof: true });
  await api("PATCH", "/messages/settings", { smtp_host: "" });
  expect(problems).toEqual([]);
  await context.close();
});
