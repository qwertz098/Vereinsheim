// The y axes of the charts. Columns: whole-number grid lines from zero (counts of people are never 2.5). Lines: from a
// little below the lowest value to a little above the highest.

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

const CLOCK = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 18000, 36000].map((s) => s * 1000);

/** Grid lines around measured values in thousandths of their unit, at most six; `clock`: whole seconds, minutes and
 * hours for times of a minute and more. */
export function lineScale(min: number, max: number, clock = false): { bottom: number; top: number; ticks: number[] } {
  const span = Math.max(max - min, Math.abs(max) * 0.02, 10);
  const p = 10 ** Math.floor(Math.log10(span / 4));
  const step = (clock && max >= 60000 && span >= 4000 ? CLOCK.find((s) => span / s <= 4) : undefined)
    ?? [1, 2, 5, 10].map((f) => f * p).find((s) => span / s <= 4) ?? 10 * p;
  const whole = Math.max(1, Math.round(step));
  let bottom = Math.floor(min / whole) * whole;
  let top = Math.ceil(max / whole) * whole;
  if (bottom === top) {
    bottom = min >= 0 ? Math.max(0, bottom - whole) : bottom - whole;
    top += whole;
  }
  return { bottom, top, ticks: Array.from({ length: Math.round((top - bottom) / whole) + 1 }, (_, i) => bottom + i * whole) };
}
