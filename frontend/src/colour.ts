// Colour arithmetic (WCAG relative luminance and contrast), shared by theme.ts and brand.ts.

export type Rgb = [number, number, number];

export function rgb(colour: string): Rgb {
  const n = Number.parseInt(colour.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function hex([r, g, b]: Rgb): string {
  return `#${[r, g, b].map((c) => Math.round(c).toString(16).padStart(2, "0")).join("")}`;
}

function luminance(c: Rgb): number {
  const lin = c.map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  }) as Rgb;
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
}

export function contrast(a: string, b: string): number {
  const [x, y] = [luminance(rgb(a)), luminance(rgb(b))].toSorted((p, q) => q - p) as [number, number];
  return (x + 0.05) / (y + 0.05);
}

/** Black or white, whichever reads better on the colour (WCAG relative luminance). */
export function onColour(colour: string): string {
  return luminance(rgb(colour)) > 0.179 ? "#000000" : "#ffffff";
}

/** The colour, moved toward `text` until it reaches 4.5:1 against `background` (links, focus rings, lines). */
export function readable(colour: string, background: string, text: string): string {
  const [from, to] = [rgb(colour), rgb(text)];
  for (let step = 0; step <= 20; step += 1) {
    const mixed = hex(from.map((c, i) => c + ((to[i] as number) - c) * (step / 20)) as Rgb);
    if (contrast(mixed, background) >= 4.5) return mixed;
  }
  return text;
}
