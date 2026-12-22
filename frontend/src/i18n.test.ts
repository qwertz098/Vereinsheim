// Texts are loaded per language: only the one in use, English when a text is missing, the du variants over the German.
import { beforeEach, expect, it, vi } from "vitest";

type I18n = typeof import("./i18n");
let fresh: I18n;
beforeEach(async () => {
  vi.resetModules();
  vi.doUnmock("./locales/de.json");
  localStorage.clear();
  localStorage.setItem("vh-locale", "de");
  fresh = await import("./i18n");
});
const loaded = (l: "en" | "de") => Object.keys(fresh.i18n.global.getLocaleMessage(l)).length > 0;

it("loads only the language in use, another one when it is chosen", async () => {
  expect([loaded("de"), loaded("en")]).toEqual([false, false]);
  await fresh.startLocale();
  expect([loaded("de"), loaded("en")]).toEqual([true, false]);
  expect(fresh.i18n.global.t("nav.members")).toBe("Mitglieder");
  await fresh.setLocale("en");
  expect(fresh.i18n.global.t("nav.members")).toBe("Members");
  expect(document.documentElement.lang).toBe("en");
});

it("shows the English text when the language lacks it", async () => {
  await fresh.startLocale();
  fresh.i18n.global.setLocaleMessage("de", {} as never);
  fresh.i18n.global.t("nav.members"); // missing: asks for English
  await vi.waitFor(() => expect(fresh.i18n.global.t("nav.members")).toBe("Members"));
  expect(fresh.currentLocale()).toBe("de");
});

it("puts the du variants over the German texts, whether chosen before or after loading", async () => {
  const text = () => fresh.i18n.global.t("join.signHint");
  fresh.setAddressForm("du");
  await fresh.startLocale();
  const du = text();
  fresh.setAddressForm("sie");
  const sie = text();
  expect(du).not.toBe(sie);
  fresh.setAddressForm("du");
  expect(text()).toBe(du);
});

it("says it otherwise in the desktop app, in every language, whether told before or after loading", async () => {
  const text = () => fresh.i18n.global.t("modules.attendance.text");
  await fresh.startLocale();
  const server = text();
  await fresh.setDesktop(true);
  const de = text();
  expect(de).not.toBe(server);
  fresh.setAddressForm("du"); // both lie over the general texts
  expect(text()).toBe(de);
  await fresh.setLocale("en"); // loaded only now
  const en = text();
  await fresh.setDesktop(false);
  expect(text()).not.toBe(en);
});

it("the last choice wins, however long an earlier one loads", async () => {
  await fresh.setLocale("en");
  const slow = fresh.setLocale("de");
  await fresh.setLocale("en");
  await slow;
  expect(fresh.currentLocale()).toBe("en");
});

it("starts in English when the language does not load", async () => {
  vi.resetModules();
  vi.doMock("./locales/de.json", () => {
    throw new Error("offline");
  });
  fresh = await import("./i18n");
  await fresh.startLocale();
  expect(fresh.currentLocale()).toBe("en");
  expect(fresh.i18n.global.t("nav.members")).toBe("Members");
  await fresh.setLocale("de"); // no texts: the language stays
  expect(fresh.currentLocale()).toBe("en");
});
