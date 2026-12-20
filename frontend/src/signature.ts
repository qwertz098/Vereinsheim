// The rule for accepting a drawn signature, the same as the server's (backend/app/documents.py, signature_problem):
// at least two distinct points, and wider or taller than a tenth of the pad's width or a path longer than 0.3 of it.

export type Point = [number, number];

/** Limits of one signature: the server refuses more. */
export const MAX_STROKES = 300;
export const MAX_POINTS_PER_STROKE = 2000;
export const MAX_POINTS = 5000;

/** A drawn signature (points 0..1 of the pad's width and height) or a typed name with its confirmation. */
export type Signature = { strokes: Point[][]; ratio: number } | { typed: string; typed_confirmed: true };

/** Why the strokes are no signature ("empty", "small"), or null when they are accepted. */
export function signatureProblem(strokes: Point[][], ratio: number): "empty" | "small" | null {
  const points = strokes.flat();
  if (new Set(points.map(([x, y]) => `${x},${y}`)).size < 2) return "empty";
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y / ratio);
  const extent = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  let length = 0;
  for (const s of strokes)
    for (let i = 1; i < s.length; i++) length += Math.hypot(s[i]![0] - s[i - 1]![0], (s[i]![1] - s[i - 1]![1]) / ratio);
  return extent <= 0.1 && length <= 0.3 ? "small" : null;
}

/** A coordinate as the server keeps it: 0..1, three decimals. */
export function coord(v: number): number {
  return Math.min(1, Math.max(0, Math.round(v * 1000) / 1000));
}
