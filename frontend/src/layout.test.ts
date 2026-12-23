// Rules that keep the pages alike: one tab bar, one row of actions, the icon set instead of characters.
import { describe, expect, it } from "vitest";

import { toWholePixel } from "./snap";
import styles from "./styles.css?raw";

const files = import.meta.glob<string>("./**/*.vue", { query: "?raw", import: "default", eager: true });
const all = Object.entries(files);

describe("shared layout", () => {
  it("has one tab bar for the administration pages (SectionTabs)", () => {
    const own = all.filter(([path, text]) => !path.endsWith("/SectionTabs.vue") && /^\.tabs\b/m.test(text)).map(([path]) => path);
    expect(own).toEqual([]);
  });
  it("keeps table cells table cells: the row of actions is an element in the cell", () => {
    expect(all.filter(([, text]) => /<td[^>]*class="[^"]*row-actions/.test(text)).map(([path]) => path)).toEqual([]);
  });
  it("draws buttons with the icon set, not with characters", () => {
    expect(all.filter(([, text]) => />\s*[‹›×✕☰↑↓]\s*<\/button>/.test(text)).map(([path]) => path)).toEqual([]);
  });
  it("defines the box for forms opened in a list once (styles.css)", () => {
    expect(all.filter(([, text]) => /^\.inline-box \{[^}]*background/m.test(text)).map(([path]) => path)).toEqual([]);
  });
});

/** The rules a component brings itself, without comments. */
const own = all.map(([path, text]) => [path, (text.split(/<style[^>]*>/)[1] ?? "").replaceAll(/\/\*[\s\S]*?\*\//g, "")] as const);

describe("one look (styles.css)", () => {
  it("has the shared classes once: a component neither copies nor changes them", () => {
    const shared = new Set([...styles.matchAll(/^\.([a-z][a-z-]*)(?= \{)/gm)].map((m) => m[1] ?? ""));
    expect(shared.size).toBeGreaterThan(15);
    const again = own.flatMap(([path, css]) =>
      [...css.matchAll(/([^{}]+)\{/g)]
        .flatMap((m) => (m[1] ?? "").split(","))
        .map((s) => /^\.([a-z-]+)$/.exec(s.trim())?.[1] ?? "")
        .filter((name) => shared.has(name))
        .map((name) => `${path}: .${name}`));
    expect(again).toEqual([]);
  });
  it("leaves the look of words, lists and links to them", () => {
    const again = own.flatMap(([path, css]) =>
      [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
        .filter((m) => /(^|[;\s])(color|background|list-style|text-decoration):/.test(m[2] ?? ""))
        .flatMap((m) => (m[1] ?? "").split(",").map((x) => x.trim()))
        .filter((x) => /^\.(ok|warn|bad|link|gone|list|plain|people)$/.test(x))
        .map((x) => `${path}: ${x}`));
    expect(again).toEqual([]);
  });
  it("does not make a state of data the class of a whole line: 'ok' would colour all of it", () => {
    expect(all.filter(([, text]) => /<(tr|li|section|div)\b[^>]*:class="\w+\.(status|state)"/.test(text)).map(([path]) => path)).toEqual([]);
  });
  it("gives every view switch its pressed state", () => {
    const silent = all.filter(([, text]) => [...text.matchAll(/<(div|nav) class="segment[\s\S]*?<\/\1>/g)].some((m) => (m[0].match(/<button/g) ?? []).length !== (m[0].match(/:aria-pressed/g) ?? []).length));
    expect(silent.map(([path]) => path)).toEqual([]);
  });
  it("takes its colours from there", () => {
    // colours that mean themselves: a picture, a QR code, white under a logo, medals, charts, a mask
    const named = ["BrandMark", "QrCode", "ColumnChart", "LineChart", "SectionTabs", "PhotoChooser", "PhotoPanel", "EntryEditor", "LookSettings", "VpnSettings", "SitePost", "SiteLayout"];
    const free = own.filter(([path, css]) => /#[\da-f]{3,8}\b|\brgba?\(/i.test(css) && !named.some((n) => path.endsWith(`/${n}.vue`)));
    expect(free.map(([path]) => path)).toEqual([]);
  });
  it("goes back from an entry to its list with BackLink, without an arrow in the text", () => {
    const de = import.meta.glob<string>("./locales/*.json", { query: "?raw", import: "default", eager: true });
    expect(Object.entries(de).filter(([, text]) => /": "[‹←]/.test(text)).map(([path]) => path)).toEqual([]);
    expect(all.filter(([, text]) => /[‹←] \{\{/.test(text)).map(([path]) => path)).toEqual([]);
  });
});

describe("icons on whole pixels", () => {
  it("moves by the missing fraction, at most half a device pixel", () => {
    expect(47.3 + toWholePixel(47.3, 1)).toBeCloseTo(47);
    expect(47.3 + toWholePixel(47.3, 2)).toBeCloseTo(47.5);
    expect(47.6 + toWholePixel(47.6, 1.5) - 71 / 1.5).toBeCloseTo(0);
    expect(Math.abs(toWholePixel(10, 1))).toBe(0);
  });
});
