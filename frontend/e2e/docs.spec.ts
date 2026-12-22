// Settings › Docs against a small Docs of the test's own (the real one was tried on 2026-12-22, docs/testing.md):
// connect, choose the kinds, the question about unknown documents, disconnect; and searching the documents.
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
