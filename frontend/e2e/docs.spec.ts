// Settings › Docs against a small Docs of the test's own (the real one was tried on 2026-12-22, docs/testing.md):
// connect, choose the kinds, the question about unknown documents, disconnect; and searching the documents.
import { EventEmitter, once } from "node:events";
import { createServer, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";

import { expect, expectNoOverflow, PHONE, test } from "./fixtures";

const send = (res: ServerResponse, status: number, value: unknown) =>
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(value));
const TOKEN = "app_test_token_of_the_browser_tests";

test("Docs: connect, choose what goes there, disconnect", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { pettycash: true }); // else no kind that is on at first can be opened here
  const stray = [{ id: "7", title: "of another installation", external_ref: { app: "vereinsheim", kind: "receipt", id: "x" }, bound_at: "2026-01-01T00:00:00" }];
  let documents = [...stray];
  let readers: unknown = null;
  const server: Server = createServer((req, res) => {
    let body = "";
    req.on("data", (part) => (body += part));
    req.on("end", () => {
      if (req.headers.authorization !== `Bearer ${TOKEN}`) return send(res, 401, { code: "unauthenticated" });
      if (req.url === "/api/v1/apps/readers") {
        readers = JSON.parse(body);
        return send(res, 200, {});
      }
      if (req.method === "DELETE") {
        documents = documents.filter((d) => !req.url?.endsWith(`/${d.id}`));
        return send(res, 200, {});
      }
      return send(res, 200, { total: documents.length, items: documents });
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  try {
    await admin.setViewportSize(PHONE);
    await admin.goto("/admin/settings/docs");
    const receipts = admin.getByRole("checkbox", { name: /Petty cash receipts/ });
    await expect(receipts).toBeChecked();
    await admin.getByLabel("Address of Docs, as this server reaches it").fill(address);
    await admin.getByRole("checkbox", { name: /Donation receipts/ }).uncheck(); // chosen before anything is sent
    await admin.getByLabel("Service token from Docs").fill("wrong");
    await admin.getByRole("button", { name: "Connect Docs" }).click();
    await expect(admin.getByRole("alert")).toContainText("Docs does not accept the service token");

    await admin.getByLabel("Service token from Docs").fill(TOKEN);
    await admin.getByRole("button", { name: "Connect Docs" }).click();
    const question = admin.getByRole("alertdialog");
    await expect(question).toContainText("there is one document from Vereinsheim that is not known here");
    await expectNoOverflow(admin, "the question about unknown documents");
    expect(readers).toBeNull(); // nothing happened yet
    await question.getByRole("button", { name: "Move to the trash and continue" }).click();
    await expect(admin.getByText(`Connected to ${address}`)).toBeVisible();
    expect(readers).toEqual({ allow: true });
    await expect.poll(() => documents.length).toBe(0); // the background run

    // the search is in the menu now; what the server answers is tested there (test_docslink.py)
    await admin.getByRole("button", { name: /^Menu/ }).click();
    await admin.getByRole("link", { name: "Documents", exact: true }).click();
    await admin.getByLabel("Words to look for").fill("ball");
    await admin.getByRole("button", { name: "Search" }).click();
    await expect(admin.getByText("Nothing found for “ball”")).toBeVisible();
    const items = [{ title: `Receipt ${"x".repeat(80)}`, text: "… two balls …", path: "/members/export.csv" }];
    await admin.route("**/api/v1/documents/search", (route) => route.fulfill({ json: { kinds: [{ kind: "receipt", items, more: true, cut: true }] } }));
    await admin.getByRole("button", { name: "Search" }).click();
    await expect(admin.getByRole("heading", { name: "Petty cash receipts" })).toBeVisible();
    await expect(admin.getByText("… two balls …")).toBeVisible();
    await expect(admin.getByRole("button", { name: `Open ${items[0].title}` })).toBeVisible();
    await expect(admin.getByText("There are more hits.")).toBeVisible();
    await expectNoOverflow(admin, "the document search");
    await admin.goto("/admin/settings/docs");

    await admin.getByRole("checkbox", { name: /Membership applications/ }).check();
    await receipts.uncheck();
    await expect(receipts).toBeEnabled();
    const kinds = (await api<{ kinds: { kind: string; on: boolean }[] }>("GET", "/docs/link")).kinds.filter((k) => k.on).map((k) => k.kind);
    expect(kinds).toEqual(["minutes", "membership"]);
    await expectNoOverflow(admin, "Settings › Docs");

    // the states only a failure or a restore brings
    const link = await api<Record<string, unknown>>("GET", "/docs/link");
    let more: Record<string, unknown> = { error: "Docs does not answer.", next_try_at: "" };
    await admin.route("**/api/v1/docs/link", (route) => route.fulfill({ json: { ...link, ...more } }));
    await admin.reload();
    await expect(admin.getByText("Docs does not answer. The next try is about to start.")).toBeVisible();
    await expect(admin.getByRole("button", { name: "Docs no longer exists" })).toBeVisible();
    more = { paused: true, refused: [{ kind: "receipt", name: "x".repeat(80), reason: "held" }] };
    await admin.reload();
    await expect(admin.getByRole("button", { name: "Forget the connection here" })).toBeVisible();
    await expect(admin.getByRole("button", { name: "Disconnect" })).toHaveCount(0);
    await admin.getByRole("button", { name: "Continue" }).click();
    await expect(admin.getByRole("alertdialog")).toContainText("Is this the Vereinsheim the club goes on working with?");
    await expectNoOverflow(admin, "Settings › Docs, paused");
    await admin.unroute("**/api/v1/docs/link");
    await admin.reload();

    await admin.getByRole("button", { name: "Disconnect" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Disconnect" }).click();
    await expect(admin.getByRole("button", { name: "Connect Docs" })).toBeVisible();
    await admin.getByRole("button", { name: /^Menu/ }).click();
    await expect(admin.getByRole("link", { name: "Documents", exact: true })).toHaveCount(0);
  } finally {
    await api("POST", "/docs/link/disconnect", { leave_copies: true }).catch(() => undefined);
    await api("PATCH", "/club/modules", { pettycash: false });
    server.close();
  }
});

test("Docs: a receipt fills in amount and day, to be checked", async ({ admin, api }) => {
  await api("PATCH", "/club/modules", { pettycash: true });
  let found: Record<string, { value: unknown; check: string }> = {};
  let down = false;
  let hold: Promise<void> | null = null;
  const server: Server = createServer((req, res) => {
    req.resume().on("end", async () => {
      if (!req.url?.endsWith("/files/inspect")) return send(res, 200, { total: 0, items: [] });
      await hold;
      if (down) return send(res, 500, { detail: "oops" });
      return send(res, 200, { check: { status: "clean" }, read: { suggestions: found } });
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const file = admin.locator("form.entry input[type=file]");
  const amount = admin.getByLabel("Amount (EUR)");
  const day = admin.locator("form.entry input[type=date]");
  const note = admin.getByTestId("reading");
  const buffer = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  const receipt = { name: "bon.png", mimeType: "image/png", buffer };
  try {
    await api("POST", "/docs/link", { url: `http://127.0.0.1:${(server.address() as AddressInfo).port}`, token: TOKEN });
    const box = await api<{ id: number }>("POST", "/pettycash/boxes", { name: `E2E Docs ${Date.now()}`, opening_balance: 5000, opening_on: "2026-01-01" });
    await admin.setViewportSize(PHONE);
    await admin.goto(`/admin/pettycash/book?box=${box.id}`);
    const today = await day.inputValue();

    found = { amount: { value: 17.96, check: "found" }, doc_date: { value: "2026-03-12", check: "found" } };
    await file.setInputFiles(receipt);
    await expect(note).toHaveText("Filled in from the receipt: Amount, Date. Please check.");
    await expect(amount).toHaveValue("17.96");
    await expect(day).toHaveValue("2026-03-12");
    await expectNoOverflow(admin, "the cash book with a receipt read");

    // the receipt goes, and what was read from it with it; what somebody typed stays
    await admin.getByRole("button", { name: "Remove" }).click();
    await expect(amount).toHaveValue("");
    await expect(day).toHaveValue(today);
    await expect(note).toHaveCount(0);
    await amount.fill("5");
    await file.setInputFiles(receipt);
    await expect(note).toHaveText("Filled in from the receipt: Date. Please check.");
    await expect(amount).toHaveValue("5");
    await admin.getByRole("button", { name: "Remove" }).click();
    await day.fill("2026-02-01");
    await file.setInputFiles(receipt);
    await expect(note).toHaveCount(0); // read, but both fields are somebody's own
    await expect(day).toHaveValue("2026-02-01");

    // booking does not wait for Docs, and its late answer does not reach the next entry
    const gate = new EventEmitter();
    hold = once(gate, "open").then(() => undefined);
    await admin.getByRole("button", { name: "Remove" }).click();
    await file.setInputFiles(receipt);
    await expect(note).toHaveText("Reading the receipt …");
    await admin.getByLabel("What for").fill("Balls");
    const late = admin.waitForResponse("**/pettycash/receipts/read");
    await admin.getByRole("button", { name: "Book expense" }).click();
    await expect(admin.getByTestId("balance")).toHaveText("€45.00");
    gate.emit("open");
    await (await late).finished();
    await admin.waitForTimeout(200); // time for a late answer to do harm
    await expect(amount).toHaveValue("");
    await expect(day).toHaveValue("2026-02-01"); // a day somebody chose stays for the next entry
    await expect(note).toHaveCount(0);

    found = {};
    await file.setInputFiles(receipt);
    await expect(note).toHaveText("Nothing to fill in was found on the receipt.");
    down = true;
    await file.setInputFiles({ ...receipt, name: "other.png" });
    await expect(note).toHaveText("The receipt could not be read just now. Please fill in the fields yourself.");
    await expect(admin.getByRole("alert")).toHaveCount(0);

    // a file that cannot be booked: the reason, gone with the file
    await file.setInputFiles({ name: "bad.pdf", mimeType: "application/pdf", buffer: Buffer.from("no pdf") });
    const problem = admin.locator("form.entry .note.error");
    await expect(problem).toBeVisible();
    await admin.getByRole("button", { name: "Remove" }).click();
    await expect(problem).toHaveCount(0);
    // switched off since the page was loaded: no word about it
    await api("PATCH", "/docs/link", { kinds: { receipt: false } });
    const off = admin.waitForResponse("**/pettycash/receipts/read");
    await file.setInputFiles(receipt);
    expect((await off).status()).toBe(409);
    await expect(note).toHaveCount(0);
  } finally {
    await api("POST", "/docs/link/disconnect", { leave_copies: true }).catch(() => undefined);
    await api("PATCH", "/club/modules", { pettycash: false });
    server.close();
  }
});
