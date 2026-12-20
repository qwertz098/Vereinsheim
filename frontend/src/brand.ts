// The Vereinsheim mark (logo F1: a roof over three people, the middle one in the second colour) and the page icons.
// A club relabels the app with its own logo and name; without a logo the mark is drawn in the club's colours.
import { contrast, onColour } from "./theme";

export const DEFAULT_PRIMARY = "#1f6fd1";
export const DEFAULT_ACCENT = "#e0a24a";

// Shapes on a 64 x 64 grid; BrandMark.vue and the favicon share them.
export const MARK = {
  roof: "M8 30 32 11l24 19",
  sides: "M13.5 52a7.5 7.5 0 0 1 15 0zm22 0a7.5 7.5 0 0 1 15 0z",
  middle: "M23.5 52a8.5 8.5 0 0 1 17 0z",
} as const;

export interface MarkColours {
  background: string;
  fg: string; // roof and the two outer people
  middle: string; // the person in the middle
}

/** Colours of the mark for a club: its main colour as background, black or white on it, the second colour in the
 * middle unless it would vanish against the background. */
export function markColours(primary: string, accent: string): MarkColours {
  const fg = onColour(primary);
  return { background: primary, fg, middle: contrast(accent, primary) >= 1.6 ? accent : fg };
}

/** The mark as an SVG document (favicon, app icon). */
export function markSvg(primary: string, accent: string): string {
  const c = markColours(primary, accent);
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">` +
    `<rect width="64" height="64" rx="14" fill="${c.background}"/>` +
    `<path d="${MARK.roof}" fill="none" stroke="${c.fg}" stroke-width="5.5" stroke-linecap="round" ` +
    `stroke-linejoin="round"/>` +
    `<circle cx="21" cy="37" r="4.3" fill="${c.fg}"/><circle cx="43" cy="37" r="4.3" fill="${c.fg}"/>` +
    `<path d="${MARK.sides}" fill="${c.fg}"/>` +
    `<circle cx="32" cy="34.5" r="4.8" fill="${c.middle}"/><path d="${MARK.middle}" fill="${c.middle}"/></svg>`
  );
}

export function markDataUrl(primary: string, accent: string): string {
  return `data:image/svg+xml,${encodeURIComponent(markSvg(primary, accent))}`;
}

export interface IconLook {
  primary: string;
  accent: string;
  logo_url: string;
}

function isDefault(value: IconLook): boolean {
  return !value.logo_url && value.primary === DEFAULT_PRIMARY && value.accent === DEFAULT_ACCENT;
}

/** The PNG of the mark in the club's colours, for the home-screen icon (iOS takes no SVG); null where no canvas. */
async function markPng(primary: string, accent: string, size: number): Promise<string | null> {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext?.("2d");
  if (!ctx) return null;
  const image = new Image();
  image.src = markDataUrl(primary, accent);
  await image.decode();
  ctx.fillStyle = primary; // full square: iOS rounds the corners itself
  ctx.fillRect(0, 0, size, size);
  ctx.drawImage(image, 0, 0, size, size);
  return canvas.toDataURL("image/png");
}

function restore(link: HTMLLinkElement): void {
  link.href = link.dataset.default ?? "";
  if (link.dataset.type) link.type = link.dataset.type;
}

/** Points the page's icons (favicon, home-screen icon) at the club's logo, at the mark in its colours, or back at the
 * shipped Vereinsheim files. The shipped addresses are kept on the elements (data-default). */
export function applyIcons(value: IconLook): void {
  const links = [...document.querySelectorAll<HTMLLinkElement>("link[rel~='icon'], link[rel='apple-touch-icon']")];
  for (const link of links) link.dataset.default ??= link.getAttribute("href") ?? "";
  for (const link of links) {
    link.dataset.type ??= link.getAttribute("type") ?? "";
    if (isDefault(value)) restore(link);
    else if (value.logo_url) {
      link.removeAttribute("type"); // the club's picture may be PNG, JPEG, WebP or SVG
      link.href = value.logo_url;
    } else if (link.rel === "apple-touch-icon") {
      void markPng(value.primary, value.accent, 180)
        .then((png) => {
          if (png) link.href = png;
        })
        .catch(() => restore(link));
    } else {
      link.type = "image/svg+xml";
      link.href = markDataUrl(value.primary, value.accent);
    }
  }
}
