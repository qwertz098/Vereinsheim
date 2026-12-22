// Icons on whole pixels (Konventionen, "Icons"): a 1 px line is only sharp when its icon starts on a whole device
// pixel, but buttons are as wide as their text (47.3 px), so what stands beside or in them does not. Every icon is
// moved by the missing fraction, and again whenever something that can push it changes its size.
const icons = new Set<HTMLElement>();
let frame = 0;

/** How far to move so that `at` lies on a whole device pixel (at most half a pixel). */
export function toWholePixel(at: number, ratio: number): number {
  return Math.round(at * ratio) / ratio - at;
}

function snap(): void {
  frame = 0;
  const ratio = window.devicePixelRatio || 1;
  for (const el of icons) el.style.translate = ""; // measure where the layout puts them
  const moves = [...icons].map((el) => {
    const { left, top, width } = el.getBoundingClientRect();
    return { el, x: toWholePixel(left, ratio), y: toWholePixel(top + window.scrollY, ratio), shown: width > 0 };
  });
  for (const { el, x, y, shown } of moves) if (shown && (x || y)) el.style.translate = `${x}px ${y}px`;
}
function later(): void {
  frame ||= requestAnimationFrame(snap);
}

const sizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(later);

const seen = new Map<Element, number>(); // how many icons each observed element can push
function watch(el: Element): void {
  const n = seen.get(el) ?? 0;
  seen.set(el, n + 1);
  if (!n) sizes?.observe(el);
}
function unwatch(el: Element): void {
  const n = (seen.get(el) ?? 1) - 1;
  if (n) seen.set(el, n);
  else {
    seen.delete(el);
    sizes?.unobserve(el);
  }
}

/** Keep the icon in `el` on whole pixels until the returned function is called. */
export function keepSharp(el: HTMLElement): () => void {
  const watched: Element[] = [];
  // what stands beside the icon and beside everything it is in can push it
  for (let at: Element | null = el; at && at !== document.body; at = at.parentElement) {
    if (at.parentElement) watched.push(...at.parentElement.children);
  }
  icons.add(el);
  watched.forEach(watch);
  if (icons.size === 1) window.addEventListener("resize", later); // also zoom and another screen
  later();
  return () => {
    icons.delete(el);
    watched.forEach(unwatch);
    if (!icons.size) window.removeEventListener("resize", later);
  };
}
