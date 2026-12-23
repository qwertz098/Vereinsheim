// Lists to send by hand from one's own WhatsApp where everyone has their own text (payment requests, reminders):
// findings 4, 8 and 19 of the review of 2026-12-22 (docs/testing.md).
import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ApiError, api } from "../../api";
import { i18n } from "../../i18n";
import { me, type Me } from "../../session";
import MessageDetail from "./MessageDetail.vue";
import type { MessageDetail as Detail, Recipient } from "./types";

vi.mock("vue-router", () => ({ useRoute: () => ({ params: { id: "5" } }), useRouter: () => ({ push: vi.fn() }) }));
enableAutoUnmount(afterEach);
beforeEach(() => {
  i18n.global.locale.value = "en";
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  me.value = null;
});

const person = (id: number, name: string, extra: Partial<Recipient> = {}): Recipient => ({
  id, member_id: id, name, about: "", channel: "whatsapp", address: "+447700900123", status: "open", error: "", sent_at: null,
  text: `Hello ${name}, 12.50`, link_text: true, ...extra,
});
const message = (recipients: Recipient[], extra: Partial<Detail> = {}): Detail => ({
  id: 5, created_at: "2026-12-22T08:00:00+00:00", created_by: "admin:anna", audience_kind: "members", audience_names: ["A"], channels: ["whatsapp"],
  route: "whatsapp", kind: "duty", whatsapp_mode: "links", subject: "Payment request", body_cleared: false, counts: { open: recipients.length },
  total: recipients.length, job: null, body: "Payment requests", body_html: "", files: [], own_texts: true, whatsapp_text: "", link_text: false, unsure: 0, eta_seconds: null, editable: false, release: null,
  recipients, ...extra,
});

async function open(detail: Detail, rights: string[]): Promise<VueWrapper> {
  me.value = { rights } as unknown as Me;
  vi.spyOn(api, "get").mockImplementation(async () => structuredClone(detail));
  const page = mount(MessageDetail, { global: { plugins: [i18n], stubs: { RouterLink: true } } });
  await flushPromises();
  return page;
}
const come = () => document.dispatchEvent(new Event("visibilitychange"));

it("links each person's own text and names the person on every control", async () => {
  const page = await open(message([person(1, "Wanda"), person(2, "Udo", { link_text: false })]), ["fees", "messages"]);
  const links = page.findAll("a.button");
  expect(decodeURIComponent(links[0]!.attributes("href") ?? "")).toContain("?text=Hello Wanda, 12.50");
  expect(links[1]!.attributes("href")).not.toContain("text=");
  expect(links.map((l) => l.attributes("aria-label"))).toEqual(["Open WhatsApp: Wanda", "Open WhatsApp: Udo"]);
  expect(page.findAll(".hand input").map((x) => x.attributes("aria-label"))).toEqual(["Wanda: sent", "Udo: sent"]);
  expect(page.find("button[aria-label='Copy text: Udo']").exists()).toBe(true); // too long for a link
  expect(page.find("button[aria-label='Copy text: Wanda']").exists()).toBe(false);
});

it("lets nobody tick off what they may not read", async () => {
  const page = await open(message([person(1, "Wanda", { text: "" })]), ["messages"]);
  expect(page.find(".hand input").attributes("disabled")).toBeDefined();
  expect(page.text()).toContain("Everyone gets their own amount here.");
  expect(page.find("a.button").exists()).toBe(false);
});

it("shows a refused tick as not ticked", async () => {
  const page = await open(message([person(1, "Wanda")]), ["fees", "messages"]);
  vi.spyOn(api, "post").mockRejectedValue(new ApiError(409, "request_settled", "paid"));
  const box = page.find<HTMLInputElement>(".hand input");
  await box.setValue(true);
  await flushPromises();
  expect(box.element.checked).toBe(false);
});

it("loads the list again when somebody comes back later", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  const page = await open(message([person(1, "Wanda")]), ["fees", "messages"]);
  come();
  await flushPromises();
  expect(api.get).toHaveBeenCalledTimes(1); // just loaded
  vi.setSystemTime(Date.now() + 120_000);
  vi.mocked(api.get).mockResolvedValue(message([person(1, "Wanda", { status: "skipped", error: "paid_meanwhile", text: "" })]));
  come();
  await flushPromises();
  expect(page.text()).toContain("paid or settled meanwhile");
  expect(page.find("a.button").exists()).toBe(false);
});
