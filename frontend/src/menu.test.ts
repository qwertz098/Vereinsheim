// The menu (menu.ts), the first page per role (router.ts) and the names of the modules; docs/testing.md maps these to
// the findings of the final review.
import { afterEach, describe, expect, it } from "vitest";

import backendModules from "../../backend/app/modules.py?raw";
import { ApiError } from "./api";
import { errorText, i18n } from "./i18n";
import { MENU, menuGroups, PLAIN_ENTRIES, SETTINGS, visibleEntries } from "./menu";
import { modules } from "./modules";
import { router, startPage } from "./router";
import { me, type Me } from "./session";

const ENTRIES = MENU.flatMap((g) => g.entries);
const MODULES = [...backendModules.matchAll(/^ {4}"(\w+)": (?:True|False),/gm)].map((m) => m[1] as string);
const signIn = (rights: string[], on: string[]) => {
  me.value = { rights } as unknown as Me;
  for (const m of MODULES) modules[m] = on.includes(m);
};
afterEach(() => {
  me.value = null;
  i18n.global.locale.value = "en";
});

describe("the menu", () => {
  it("asks for the same right as the page, and names every module and page", () => {
    expect(MODULES.length).toBeGreaterThan(16);
    for (const e of [...ENTRIES, SETTINGS]) {
      const route = router.getRoutes().find((r) => r.name === e.key);
      expect(route?.path.split("/")[2], e.key).toMatch(new RegExp(`^${e.key}\\b`));
      expect(route?.meta.right ?? "any", e.key).toBe(e.right);
      expect(i18n.global.te(`nav.${e.key}`), e.key).toBe(true);
    }
    for (const m of MODULES) {
      expect(ENTRIES.some((e) => e.module === m), m).toBe(true);
      for (const text of ["name", "text"]) expect(i18n.global.te(`modules.${m}.${text}`), m).toBe(true);
    }
  });

  it("shows a few pages plainly and groups more; a group with one page is that page", () => {
    signIn(["members.read", "members", "fees"], ["fees"]);
    expect(menuGroups()).toEqual([{ key: null, entries: visibleEntries() }]);
    expect(visibleEntries().length).toBeLessThanOrEqual(PLAIN_ENTRIES);
    signIn(["members.read", "members", "fees", "attendance", "messages"], ["fees", "portal", "attendance", "messages"]);
    expect(menuGroups().map((g) => g.key ?? g.entries.map((e) => e.key))).toEqual(["members", ["fees"], ["attendance"], ["guides"], ["messages"]]);
  });
});

describe("the first page", () => {
  const cases: [string, string[], string[], string, string?][] = [
    ["homepage", ["homepage", "coaches"], ["homepage"], "homepage"],
    ["homepage, website off", ["homepage", "coaches"], [], "settings", "account"],
    ["petty cash", ["pettycash"], ["pettycash"], "pettycash"],
    ["petty cash off", ["pettycash"], [], "settings", "account"],
    ["secretary off", ["assembly.minutes"], ["fees"], "settings", "account"],
    ["facilities off, qualifications on", ["facilities", "qualifications"], ["qualifications"], "qualifications"],
    ["backup", ["backup"], [], "settings", "backup"],
    ["treasurer", ["members.read", "fees"], ["fees"], "members"],
  ];
  it.each(cases)("%s", (_, rights, on, name, tab) => {
    signIn(rights, on);
    expect(startPage()).toEqual(tab ? { name, params: { tab } } : { name });
  });
});

it("names a switched-off module as the settings do", () => {
  const err = new ApiError(409, "module_off", "The module “pettycash” is switched off (Settings › Modules).", ["pettycash"]);
  expect(errorText(err)).toBe("The module “Petty cash” is switched off (Settings › Modules).");
  i18n.global.locale.value = "de";
  expect(errorText(err)).toBe("Das Modul „Handkasse“ ist ausgeschaltet (Einstellungen › Module).");
});
