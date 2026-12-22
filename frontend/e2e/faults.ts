// What the layout tests look for on a page (layout.spec.ts, guides.spec.ts).
import type { Page } from "@playwright/test";

// 1100 px: the narrowest with the whole menu
const SIZES = [{ width: 360, height: 780 }, { width: 768, height: 1024 }, { width: 1100, height: 800 }, { width: 1280, height: 900 }];

/** What is wrong with the layout of the page as it stands, in words. */
export function faults(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    interface Box { l: number; t: number; r: number; b: number }
    const out = new Set<string>();
    const width = document.documentElement.clientWidth;
    if (document.documentElement.scrollWidth > width) out.add(`${document.documentElement.scrollWidth}px wide in a ${width}px window`);

    // floating on purpose (the save bar over the form, the first column over the scrolled ones): not looked at
    const floats = (e: Element | null): boolean => e !== null && (["sticky", "fixed"].includes(getComputedStyle(e).position) || floats(e.parentElement));
    // kept for screen readers only (clipped to nothing)
    const clipped = (e: Element | null): boolean => e !== null && (getComputedStyle(e).clip !== "auto" || clipped(e.parentElement));
    const shown = (e: Element) => e.checkVisibility({ visibilityProperty: true, contentVisibilityAuto: true }) && !floats(e) && !clipped(e);
    // what is left of a box after the scrolling and cutting elements around it
    // oxlint-disable-next-line unicorn/consistent-function-scoping -- runs in the page
    const cut = (r: DOMRect, from: Element | null): Box => {
      const box = { l: r.left, t: r.top, r: r.right, b: r.bottom };
      for (let p = from; p && p !== document.body; p = p.parentElement) {
        if (getComputedStyle(p).overflow === "visible") continue;
        const q = p.getBoundingClientRect();
        box.l = Math.max(box.l, q.left);
        box.t = Math.max(box.t, q.top);
        box.r = Math.min(box.r, q.right);
        box.b = Math.min(box.b, q.bottom);
      }
      return box;
    };
    const items: { e: Element; box: Box; text: string }[] = [];
    for (const e of document.querySelectorAll("button, a, input, select, textarea")) {
      if (!shown(e)) continue;
      const inline = getComputedStyle(e).display === "inline";
      for (const r of inline ? e.getClientRects() : [e.getBoundingClientRect()]) {
        items.push({ e, box: cut(r, e.parentElement), text: `<${e.localName}> ${(e.textContent || e.getAttribute("aria-label") || "").trim().slice(0, 40)}` });
      }
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const e = n.parentElement;
      const text = n.textContent?.trim();
      if (!e || !text || e.closest("button, a, select, textarea, svg, script, style") || !shown(e)) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) items.push({ e, box: cut(r, e), text: text.slice(0, 40) });
    }
    items.forEach((a, i) => {
      for (const b of items.slice(i + 1)) {
        if (a.e.contains(b.e) || b.e.contains(a.e)) continue;
        const w = Math.min(a.box.r, b.box.r) - Math.max(a.box.l, b.box.l);
        const h = Math.min(a.box.b, b.box.b) - Math.max(a.box.t, b.box.t);
        if (w > 3 && h > 4) out.add(`"${a.text}" and "${b.text}" lie over each other`);
      }
    });

    const tab = document.querySelector(".tabs a.active")?.getBoundingClientRect();
    if (tab && (tab.left < 0 || tab.right > width)) out.add("the open tab is out of sight");
    // oxlint-disable-next-line unicorn/consistent-function-scoping -- runs in the page
    const off = (v: number) => Math.abs(v - Math.round(v)) > 0.02;
    for (const e of document.querySelectorAll("svg.wb-ico")) {
      if (!e.checkVisibility()) continue;
      const r = e.getBoundingClientRect();
      if (off(r.left) || off(r.top + window.scrollY)) out.add(`the icon of "${e.closest("button, a")?.textContent?.trim()}" stands at ${r.left}, ${r.top}`);
    }
    return [...out];
  });
}

/** The faults at phone, tablet and desktop size, each named with `where`. */
export async function faultsAtSizes(page: Page, where: string): Promise<string[]> {
  const found: string[] = [];
  for (const size of SIZES) {
    await page.setViewportSize(size);
    // two frames: the layout, then the icons moved onto whole pixels
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(ok)))));
    found.push(...(await faults(page)).map((f) => `${where} at ${size.width}: ${f}`));
  }
  return found;
}
