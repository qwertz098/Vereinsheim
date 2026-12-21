// The fonts a club can choose for its website (all SIL OFL, bundled: they load without internet and without telling
// a font service who reads the site). Only the chosen ones are loaded, when the website is opened.
export const FONTS = ["plex", "system", "oswald", "lora", "nunito"] as const;
export type Font = (typeof FONTS)[number];

export const FONT_FAMILY: Record<Font, string> = {
  plex: '"IBM Plex Sans", system-ui, sans-serif',
  system: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
  oswald: '"Oswald", "Arial Narrow", sans-serif',
  lora: '"Lora", Georgia, serif',
  nunito: '"Nunito", system-ui, sans-serif',
};

const loaders: Record<Font, () => Promise<unknown>> = {
  plex: async () => undefined, // part of the app already
  system: async () => undefined,
  oswald: () => Promise.all([import("@fontsource/oswald/400.css"), import("@fontsource/oswald/600.css")]),
  lora: () => Promise.all([import("@fontsource/lora/400.css"), import("@fontsource/lora/600.css")]),
  nunito: () => Promise.all([import("@fontsource/nunito/400.css"), import("@fontsource/nunito/700.css")]),
};

export function isFont(value: string): value is Font {
  return (FONTS as readonly string[]).includes(value);
}

export async function loadFont(font: string): Promise<string> {
  const key: Font = isFont(font) ? font : "plex";
  await loaders[key]().catch(() => undefined);
  return FONT_FAMILY[key];
}
