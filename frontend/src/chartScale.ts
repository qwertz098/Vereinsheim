// The y axis of the column charts: whole-number grid lines (counts of people are never 2.5).

/** A whole-number step (1, 2, 5, 10, 20, 25, 50 …) giving at most five grid lines, and the top of the axis. */
export function scale(max: number): { step: number; top: number; ticks: number[] } {
  let step = 1;
  if (max > 0) {
    const p = 10 ** Math.max(0, Math.floor(Math.log10(max)) - 1);
    step = [1, 2, 2.5, 5, 10, 20, 25, 50].map((f) => f * p).find((s) => Number.isInteger(s) && max / s <= 5) ?? 100 * p;
  }
  const top = max > 0 ? Math.ceil(max / step) * step : 4;
  return { step, top, ticks: Array.from({ length: top / step + 1 }, (_, i) => i * step) };
}
