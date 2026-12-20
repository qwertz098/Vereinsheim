import { describe, expect, it } from "vitest";

import { applyIcons, DEFAULT_ACCENT, DEFAULT_PRIMARY, markColours, markSvg } from "./brand";

describe("mark", () => {
  it("draws Vereinsheim's colours by default", () => {
    expect(markColours(DEFAULT_PRIMARY, DEFAULT_ACCENT)).toEqual({
      background: DEFAULT_PRIMARY,
      fg: "#ffffff",
      middle: DEFAULT_ACCENT,
    });
  });

  it("keeps the mark readable on a light club colour and with a second colour close to the first", () => {
    expect(markColours("#ffd400", "#c00000").fg).toBe("#000000");
    expect(markColours("#1f6fd1", "#2070d0").middle).toBe("#ffffff");
  });

  it("puts the club's colours into the SVG", () => {
    const svg = markSvg("#006633", "#ffcc00");
    expect(svg).toContain('fill="#006633"');
    expect(svg).toContain('fill="#ffcc00"');
  });
});

function setUp(): HTMLLinkElement[] {
  document.head.innerHTML =
    '<link rel="icon" href="/icons/favicon-32.png" type="image/png"><link rel="icon" href="/favicon.svg" type="image/svg+xml">';
  return [...document.querySelectorAll("link")];
}

describe("page icons", () => {
  it("uses the club's logo, the mark in its colours, or the shipped files", () => {
    const [png, svg] = setUp() as [HTMLLinkElement, HTMLLinkElement];
    applyIcons({ primary: DEFAULT_PRIMARY, accent: DEFAULT_ACCENT, logo_url: "/api/v1/public/club/logo?v=1" });
    expect(svg.getAttribute("href")).toBe("/api/v1/public/club/logo?v=1");
    expect(png.hasAttribute("type")).toBe(false);
    applyIcons({ primary: "#006633", accent: "#ffcc00", logo_url: "" });
    expect(svg.getAttribute("href")).toMatch(/^data:image\/svg\+xml,/);
    applyIcons({ primary: DEFAULT_PRIMARY, accent: DEFAULT_ACCENT, logo_url: "" });
    expect(svg.getAttribute("href")).toBe("/favicon.svg");
    expect(png.getAttribute("href")).toBe("/icons/favicon-32.png");
    expect(png.getAttribute("type")).toBe("image/png");
  });
});
