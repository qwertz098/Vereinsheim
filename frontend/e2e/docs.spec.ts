// Settings › Docs against a small Docs of the test's own (the real one was tried on 2026-12-22, docs/testing.md):
// connect, choose the kinds, the question about unknown documents, disconnect.
import { createServer, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";

import { expect, expectNoOverflow, PHONE, test } from "./fixtures";

const send = (res: ServerResponse, status: number, value: unknown) =>
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(value));
const TOKEN = "app_test_token_of_the_browser_tests";

test("Docs: connect, choose what goes there, disconnect", async ({ admin, api }) => {
  const stray = [{ id: "7", title: "of another installation", external_ref: { app: "vereinsheim", kind: "receipt", id: "x" }, bound_at: "2026-01-01T00:00:00" }];
  let documents = [...stray];
  let canRead: { url: string; token: string } | null = null;
  const server: Server = createServer((req, res) => {
    let body = "";
    req.on("data", (part) => (body += part));
    req.on("end", () => {
      if (req.headers.authorization !== `Bearer ${TOKEN}`) return send(res, 401, { code: "unauthenticated" });
      if (req.url === "/api/v1/apps/links") {
        canRead = JSON.parse(body) as { url: string; token: string };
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
    await expect(receipts).toBeDisabled(); // nothing to choose before there is a Docs
    await admin.getByLabel("Address of Docs, as this server reaches it").fill(address);
    await admin.getByLabel("Address of Docs in the browser").fill("https://docs.example.org");
    await admin.getByLabel("Service token from Docs").fill("wrong");
    await admin.getByRole("button", { name: "Connect Docs" }).click();
    await expect(admin.getByRole("alert")).toContainText("Docs does not accept the service token");

    await admin.getByLabel("Service token from Docs").fill(TOKEN);
    await admin.getByRole("button", { name: "Connect Docs" }).click();
    const question = admin.getByRole("alertdialog");
    await expect(question).toContainText("there is one document from Vereinsheim that is not known here");
    await expectNoOverflow(admin, "the question about unknown documents");
    expect(canRead).toBeNull(); // nothing happened yet
    await question.getByRole("button", { name: "Move to the trash and continue" }).click();
    await expect(admin.getByText(`Connected to ${address}`)).toBeVisible();
    expect(canRead).toMatchObject({ url: "http://vereinsheim:8000" });
    await expect.poll(() => documents.length).toBe(0); // the background run
    await expect(admin.getByRole("link", { name: "Open the club's documents in Docs" })).toHaveAttribute("href", "https://docs.example.org/documents?app=vereinsheim");

    await admin.getByRole("checkbox", { name: /Membership applications/ }).check();
    await receipts.uncheck();
    await expect(receipts).toBeEnabled();
    const kinds = (await api<{ kinds: { kind: string; on: boolean }[] }>("GET", "/docs/link")).kinds.filter((k) => k.on).map((k) => k.kind);
    expect(kinds).toEqual(["minutes", "donation", "membership"]);
    await expectNoOverflow(admin, "Settings › Docs");

    await admin.getByRole("button", { name: "Disconnect" }).click();
    await admin.getByRole("alertdialog").getByRole("button", { name: "Disconnect" }).click();
    await expect(admin.getByRole("button", { name: "Connect Docs" })).toBeVisible();
  } finally {
    await api("POST", "/docs/link/disconnect", { leave_copies: true }).catch(() => undefined);
    server.close();
  }
});
