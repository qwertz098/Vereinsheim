// Shared fixtures: every page fails its test on a console error, an uncaught exception or a Content-Security-Policy
// violation; `admin` is a page signed in as the first administrator, `api` calls the API like the web app does.
import { expect, test as base, type APIRequestContext, type Page } from "@playwright/test";

import { ADMIN } from "./global-setup";

export { expect };

export const PHONE = { width: 390, height: 844 };
export const DESKTOP = { width: 1280, height: 800 };

type Api = <T = Record<string, unknown>>(method: string, path: string, data?: unknown) => Promise<T>;

function url(): string {
  const found = process.env.E2E_URL;
  if (!found) throw new Error("E2E_URL is not set (global setup did not run)");
  return found;
}

export async function callApi<T>(request: APIRequestContext, method: string, path: string, data?: unknown): Promise<T> {
  const r = await request.fetch(`${url()}/api/v1${path}`, {
    method,
    data: data === undefined ? undefined : JSON.stringify(data),
    headers: { "X-Vereinsheim": "1", "Content-Type": "application/json" },
  });
  const body = (await r.json()) as T;
  expect(r.status(), `${method} ${path}: ${JSON.stringify(body)}`).toBe(200);
  return body;
}

/** Problems the page reported: console errors, uncaught exceptions, CSP violations (reported by the page itself). */
export async function watch(page: Page, problems: string[]): Promise<void> {
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    // The browser logs every 4xx answer of the API (a wrong password, an invalid link): answers the app handles
    // and shows, not faults. Server errors (5xx) and anything else still count.
    const answer = /status of (\d{3})/.exec(m.text());
    if (answer?.[1]?.startsWith("4") && m.location().url.includes("/api/")) return;
    problems.push(`console: ${m.text()} (${m.location().url})`);
  });
  page.on("pageerror", (e) => problems.push(`exception: ${e.message}`));
  // confirmations belong in the page (decisions, review of step 3c); a browser dialog is a fault
  page.on("dialog", (d) => {
    problems.push(`dialog: ${d.message()}`);
    void d.dismiss();
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      console.error(`CSP violation: ${e.violatedDirective} ${e.blockedURI}`);
    });
  });
}

/** No sideways scrolling: the page is not wider than the window. */
export async function expectNoOverflow(page: Page, where: string): Promise<void> {
  const [scroll, client] = await page.evaluate(() => [document.documentElement.scrollWidth,
    document.documentElement.clientWidth]);
  expect(scroll, `${where} is ${scroll}px wide in a ${client}px window`).toBeLessThanOrEqual(client);
}

/** Draws a stroke across a signature field with the mouse. */
export async function sign(page: Page): Promise<void> {
  const pad = page.getByRole("img", { name: /signature field/i }).first();
  await pad.scrollIntoViewIfNeeded();
  const box = await pad.boundingBox();
  if (!box) throw new Error("no signature field");
  const y = box.y + box.height / 2;
  await page.mouse.move(box.x + box.width * 0.1, y);
  await page.mouse.down();
  for (let i = 1; i <= 10; i++) {
    await page.mouse.move(box.x + box.width * (0.1 + i * 0.07), y + (i % 2 ? -15 : 15), { steps: 2 });
  }
  await page.mouse.up();
}

export const test = base.extend<{ problems: string[]; admin: Page; api: Api }>({
  // Playwright reads a fixture's dependencies from its first parameter, which must be an object pattern
  // oxlint-disable-next-line no-empty-pattern
  baseURL: async ({}, use) => {
    await use(url());
  },
  problems: async ({ page }, use) => {
    const problems: string[] = [];
    await watch(page, problems);
    await use(problems);
    expect(problems, "the page reported problems").toEqual([]);
  },
  admin: async ({ page, problems }, use) => {
    void problems; // watch the page
    const r = await page.request.post(`${url()}/api/v1/auth/login`, { data: ADMIN });
    expect(r.status()).toBe(200);
    await use(page);
  },
  api: async ({ page }, use) => {
    await use((method, path, data) => callApi(page.request, method, path, data));
  },
});
