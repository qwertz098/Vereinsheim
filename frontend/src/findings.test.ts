// Small things the walk through a club's years found (docs/testing.md).
import { createI18n } from "vue-i18n";
import { expect, it } from "vitest";

import { nextWeekday } from "./dates";
import de from "./locales/de.json";
import en from "./locales/en.json";
import { reachOf } from "./views/assembly/reach";
import peopleTable from "./views/badges/PeopleTable.vue?raw";
import styles from "./styles.css?raw";
import feeRuns from "./views/fees/FeeRuns.vue?raw";
import vpnSettings from "./views/settings/VpnSettings.vue?raw";
import type { InvitePreview } from "./views/assembly/types";

it("says one entry in the singular", () => {
  const i18n = createI18n({ legacy: false, locale: "de", messages: { de, en } });
  const { t } = i18n.global;
  for (const key of ["coachApp.waiting", "coachApp.queueSent"]) {
    expect(t(key, [1], 1)).not.toContain("Einträge");
    expect(t(key, [2], 2)).toContain("Einträge");
  }
});

it("has a name for every column the member import knows", () => {
  for (const name of ["account_details", "account_holder", "iban"]) {
    expect(de.setup.fields).toHaveProperty(name);
    expect(en.setup.fields).toHaveProperty(name);
  }
});

it("proposes no weekend for the collection", () => {
  expect(nextWeekday("2026-11-21")).toBe("2026-11-23"); // Saturday
  expect(nextWeekday("2026-11-22")).toBe("2026-11-23"); // Sunday
  expect(nextWeekday("2026-11-24")).toBe("2026-11-24");
});

it("counts letters when no e-mail can be sent", () => {
  const p = { emails: 43, letters: 2, email_ready: false, forms: ["email", "post"] } as unknown as InvitePreview;
  expect(reachOf(p)).toEqual({ emails: 0, letters: 45 });
  expect(reachOf({ ...p, email_ready: true })).toEqual({ emails: 43, letters: 2 });
});

it("says one month in the singular in a fee run's lines", () => {
  for (const [locale, one, two] of [["de", "1 Monat", "2 Monate"], ["en", "1 month", "2 months"]] as const) {
    const { t } = createI18n({ legacy: false, locale, messages: { de, en } }).global;
    expect(t("fees.runs.months", [1], 1)).toBe(one);
    expect(t("fees.runs.months", [2], 2)).toBe(two);
  }
  expect(feeRuns).toContain('t("fees.runs.months", [line.months], line.months)');
});

it("breaks a name in the badge table between words, not between letters", () => {
  // the table scrolls sideways on a phone: with "anywhere" the name column shrank to one letter per line
  expect(styles).toMatch(/\.scroll > table td:first-child :is\(a, button\) \{\s*overflow-wrap: break-word;/);
  expect(peopleTable).toContain('<div class="scroll">');
  expect(peopleTable).not.toContain("overflow-wrap");
});

it("ends the VPN's last step without a colon where no address of the administration follows", () => {
  for (const texts of [de, en]) {
    expect(texts.settings.vpn.step4.endsWith(":")).toBe(true);
    expect(texts.settings.vpn.step4Plain.endsWith(".")).toBe(true);
  }
  expect(vpnSettings).toContain('t(view.admin_url ? "settings.vpn.step4" : "settings.vpn.step4Plain")');
});
