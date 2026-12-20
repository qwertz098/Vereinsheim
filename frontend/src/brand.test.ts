import { describe, expect, it } from "vitest";

import favicon from "../public/favicon.svg?raw";
import { applyIcons, DEFAULT_ACCENT, DEFAULT_PRIMARY, iconLinks, isDefaultLook, markColours, markSvg } from "./brand";

const LOOK = { primary: DEFAULT_PRIMARY, accent: DEFAULT_ACCENT, logo_url: "", icon_url: "", mark_url: "" };

describe("mark", () => {
  it("draws Vereinsheim's colours by default", () => {
    expect(markColours(DEFAULT_PRIMARY, DEFAULT_ACCENT)).toEqual({
      background: DEFAULT_PRIMARY,
      fg: "#ffffff",
      middle: DEFAULT_ACCENT,
      outline: null,
    });
  });

  it("is the shipped favicon (backend/app/brand.py draws the same, tests/test_brand.py)", () => {
    expect(markSvg(DEFAULT_PRIMARY, DEFAULT_ACCENT)).toBe(favicon.trim());
  });

  it("keeps the second colour, outlined where it is close to the main colour", () => {
    expect(markColours("#ffd400", "#c00000").fg).toBe("#000000");
    expect(markColours("#1f6fd1", "#2070d0")).toMatchObject({ middle: "#2070d0", outline: "#ffffff" });
    expect(markSvg("#006633", "#007030")).toContain('<g fill="#007030" stroke="#ffffff" stroke-width="3"');
  });

  it("puts the club's colours into the SVG", () => {
    const svg = markSvg("#006633", "#ffcc00");
    expect(svg).toContain('fill="#006633"');
    expect(svg).toContain('fill="#ffcc00"');
    expect(svg).not.toContain('stroke-width="3"');
  });

  it("takes colours in any case as the defaults", () => {
    expect(isDefaultLook({ ...LOOK, primary: "#1F6FD1", accent: "#E0A24A" })).toBe(true);
  });
});

function setUp(): void {
  document.head.innerHTML =
    '<link rel="icon" href="/icons/favicon-32.png" sizes="32x32" type="image/png">' +
    '<link rel="icon" href="/favicon.svg" type="image/svg+xml">' +
    '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">';
}

function links(): string[] {
  return [...document.head.querySelectorAll("link")].map((l) => l.outerHTML);
}

describe("page icons", () => {
  it("uses the club's square icon or logo, the mark in its colours, or the shipped files", () => {
    setUp();
    const shipped = links();
    applyIcons({ ...LOOK, logo_url: "/api/v1/public/club/logo?v=1", icon_url: "/api/v1/public/club/icon?v=2" });
    expect(links()).toEqual([
      '<link rel="icon" href="/api/v1/public/club/icon?v=2">',
      '<link rel="apple-touch-icon" href="/api/v1/public/club/icon?v=2">',
    ]);
    applyIcons({ ...LOOK, logo_url: "/api/v1/public/club/logo?v=1" });
    expect(links()[0]).toBe('<link rel="icon" href="/api/v1/public/club/logo?v=1">'); // no type, no sizes
    applyIcons({ ...LOOK, primary: "#006633", accent: "#ffcc00", mark_url: "/api/v1/public/club/mark?v=1" });
    expect(links()[0]).toBe('<link rel="icon" href="/api/v1/public/club/mark?v=1" type="image/svg+xml">');
    applyIcons(LOOK);
    expect(links()).toEqual(shipped);
  });

  it("matches the server's links for a club without logo", () => {
    expect(iconLinks({ ...LOOK, primary: "#006633", mark_url: "/m", icon_url: "/i" })).toEqual([
      { rel: "icon", href: "/m", type: "image/svg+xml" },
      { rel: "apple-touch-icon", href: "/i" },
    ]);
  });
});
