// The Vereinsheim mark (logo F1: a roof over three people, the middle one in the second colour), the page icons and
// the preparation of a club's logo. A club relabels the app with its own logo and name; without a logo the mark is
// drawn in the club's colours. backend/app/brand.py draws the same mark and the same icon links (page head served by
// the server); frontend/public/favicon.svg is written from it, and tests on both sides check that all agree.
import { contrast, onColour } from "./colour";

export const DEFAULT_PRIMARY = "#1f6fd1";
export const DEFAULT_ACCENT = "#e0a24a";
export const DEFAULT_NAME = "Vereinsheim";
/** Below this contrast between second and main colour, the middle person gets an outline in the foreground colour. */
const OUTLINE_BELOW = 1.6;

// Shapes on a 64 x 64 grid.
export const MARK = {
  roof: "M8 30 32 11l24 19",
  sides: "M13.5 52a7.5 7.5 0 0 1 15 0zm22 0a7.5 7.5 0 0 1 15 0z",
  middle: "M23.5 52a8.5 8.5 0 0 1 17 0z",
} as const;

export interface MarkColours {
  background: string;
  fg: string; // roof and the two outer people
  middle: string; // the person in the middle: always the second colour
  outline: string | null; // around the middle person when the second colour is close to the main colour
}

/** Colours of the mark for a club: its main colour as background, black or white on it, the second colour in the
 * middle, outlined in the foreground colour where it would otherwise vanish against the background. */
export function markColours(primary: string, accent: string): MarkColours {
  const fg = onColour(primary);
  return { background: primary, fg, middle: accent, outline: contrast(accent, primary) < OUTLINE_BELOW ? fg : null };
}

/** The mark as an SVG document (colours #rrggbb). Must stay equal to mark_svg in backend/app/brand.py. */
export function markSvg(primary: string, accent: string): string {
  const c = markColours(primary, accent);
  const outline = c.outline
    ? ` stroke="${c.outline}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"`
    : "";
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">` +
    `<rect width="64" height="64" rx="14" fill="${c.background}"/>` +
    `<path d="${MARK.roof}" fill="none" stroke="${c.fg}" stroke-width="5.5" stroke-linecap="round" ` +
    `stroke-linejoin="round"/>` +
    `<g fill="${c.fg}"><circle cx="21" cy="37" r="4.3"/><circle cx="43" cy="37" r="4.3"/>` +
    `<path d="${MARK.sides}"/></g>` +
    `<g fill="${c.middle}"${outline}><circle cx="32" cy="34.5" r="4.8"/><path d="${MARK.middle}"/></g></svg>`
  );
}

export function markDataUrl(primary: string, accent: string): string {
  return `data:image/svg+xml,${encodeURIComponent(markSvg(primary, accent))}`;
}

export interface IconLook {
  primary: string;
  accent: string;
  logo_url: string;
  icon_url: string;
  mark_url: string;
}

export function isDefaultLook(value: Pick<IconLook, "primary" | "accent" | "logo_url">): boolean {
  return (
    !value.logo_url &&
    value.primary.toLowerCase() === DEFAULT_PRIMARY &&
    value.accent.toLowerCase() === DEFAULT_ACCENT
  );
}

export interface IconLink {
  rel: string;
  href: string;
  type?: string;
  sizes?: string;
}

const SHIPPED_APPLE = "/icons/apple-touch-icon.png";

/** The page's icon links; icon_links in backend/app/brand.py gives the same for the served page. */
export function iconLinks(value: IconLook): IconLink[] {
  if (isDefaultLook(value)) {
    return [
      { rel: "icon", href: "/icons/favicon-32.png", sizes: "32x32", type: "image/png" },
      { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
      { rel: "apple-touch-icon", href: SHIPPED_APPLE },
    ];
  }
  if (value.logo_url) {
    const square = value.icon_url || value.logo_url;
    return [
      { rel: "icon", href: square },
      { rel: "apple-touch-icon", href: square },
    ];
  }
  return [
    { rel: "icon", href: value.mark_url || markDataUrl(value.primary, value.accent), type: "image/svg+xml" },
    { rel: "apple-touch-icon", href: value.icon_url || SHIPPED_APPLE },
  ];
}

function canvas(size: number): [HTMLCanvasElement, CanvasRenderingContext2D] | null {
  const element = document.createElement("canvas");
  element.width = element.height = size;
  const ctx = element.getContext?.("2d");
  return ctx ? [element, ctx] : null;
}

async function loadImage(src: string): Promise<HTMLImageElement> {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

/** The mark in the club's colours as a square PNG for the home screen (iOS takes no SVG): a full square in the main
 * colour (the systems round the corners) with the mark in the inner 80 %, like the shipped icon. Null where no
 * canvas. */
export async function markPng(primary: string, accent: string, size: number): Promise<string | null> {
  const drawn = canvas(size);
  if (!drawn) return null;
  const [element, ctx] = drawn;
  const image = await loadImage(markDataUrl(primary, accent));
  ctx.fillStyle = primary;
  ctx.fillRect(0, 0, size, size);
  const inner = Math.round(size * 0.8);
  const at = Math.round((size - inner) / 2);
  ctx.drawImage(image, at, at, inner, inner);
  return element.toDataURL("image/png");
}

let iconCalls = 0;

/** Sets the page's icons (favicon, home-screen icon) for the look: the club's square icon or logo, the mark in its
 * colours, or the shipped Vereinsheim files. Without a stored icon the home-screen icon in club colours is drawn here;
 * a result that arrives after a newer call is dropped. */
export function applyIcons(value: IconLook): void {
  const call = ++iconCalls;
  for (const old of document.querySelectorAll("link[rel~='icon'], link[rel='apple-touch-icon']")) old.remove();
  for (const spec of iconLinks(value)) {
    const link = document.createElement("link");
    link.rel = spec.rel;
    link.href = spec.href;
    if (spec.sizes) link.setAttribute("sizes", spec.sizes);
    if (spec.type) link.type = spec.type;
    document.head.append(link);
    if (spec.rel === "apple-touch-icon" && spec.href === SHIPPED_APPLE && !isDefaultLook(value)) {
      void markPng(value.primary, value.accent, 180)
        .then((png) => {
          if (png && call === iconCalls) link.href = png;
        })
        .catch(() => undefined); // the shipped icon stays
    }
  }
}

export const MAX_LOGO_BYTES = 200 * 1024;
const MAX_PICK_BYTES = 10 * 1024 * 1024; // larger raster pictures are scaled down, if they then fit
export const MAX_LOGO_SIDE = 1024;
export const ICON_SIZE = 512;

export interface PreparedLogo {
  logo: string; // data URL to store as the logo
  icon: string; // data URL of the square icon (PNG or JPEG)
}

function readFile(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(String(reader.result)));
    reader.addEventListener("error", () => reject(reader.error));
    reader.readAsDataURL(file);
  });
}

function dataUrlBytes(url: string): number {
  return Math.floor(((url.length - url.indexOf(",") - 1) * 3) / 4);
}

/** The picture contained in a white square (logo on the home screen and in the tab): never a strip, never black
 * behind transparency. PNG, or JPEG where the PNG would be too large. */
export function squareIcon(image: HTMLImageElement, size = ICON_SIZE): string | null {
  const drawn = canvas(size);
  if (!drawn) return null;
  const [element, ctx] = drawn;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, size, size);
  const [w, h] = [image.naturalWidth || size, image.naturalHeight || size];
  const room = size * 0.88;
  const scale = Math.min(room / w, room / h);
  const [dw, dh] = [w * scale, h * scale];
  ctx.drawImage(image, (size - dw) / 2, (size - dh) / 2, dw, dh);
  const png = element.toDataURL("image/png");
  return dataUrlBytes(png) <= MAX_LOGO_BYTES ? png : element.toDataURL("image/jpeg", 0.9);
}

/** Checks a chosen logo file and prepares it for upload: a raster picture larger than 1024 px is scaled down, and the
 * square icon is drawn from it. Throws { code, args } for the error note. */
export async function prepareLogo(file: File): Promise<PreparedLogo> {
  const svg = file.type === "image/svg+xml";
  if (file.size > (svg ? MAX_LOGO_BYTES : MAX_PICK_BYTES)) throw { code: "logo_too_large", args: ["200 KB"] };
  let logo = await readFile(file);
  let image: HTMLImageElement;
  try {
    image = await loadImage(logo);
  } catch {
    throw { code: "bad_logo", args: [] };
  }
  const side = Math.max(image.naturalWidth, image.naturalHeight);
  if (!svg && side > MAX_LOGO_SIDE) {
    const scale = MAX_LOGO_SIDE / side;
    const element = document.createElement("canvas");
    element.width = Math.max(1, Math.round(image.naturalWidth * scale));
    element.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const ctx = element.getContext("2d");
    if (!ctx) throw { code: "bad_logo", args: [] };
    ctx.drawImage(image, 0, 0, element.width, element.height);
    logo = element.toDataURL(file.type === "image/jpeg" ? "image/jpeg" : "image/png", 0.9);
    if (dataUrlBytes(logo) > MAX_LOGO_BYTES) logo = element.toDataURL("image/webp", 0.9);
    image = await loadImage(logo);
  }
  if (dataUrlBytes(logo) > MAX_LOGO_BYTES) throw { code: "logo_too_large", args: ["200 KB"] };
  const icon = squareIcon(image);
  if (!icon) throw { code: "bad_logo", args: [] };
  return { logo, icon };
}
