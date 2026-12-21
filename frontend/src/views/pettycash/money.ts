// Amounts of the petty cash in the club's currency (the server names it; EUR until the club setting for currencies
// exists). Euros go through the app's own helper, so they look like every other amount.
import { money } from "../../money";

export function cash(minor: number, locale: string, currency = "EUR"): string {
  if (currency === "EUR") return money(minor, locale, "EUR", 2);
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency }).format(minor / 100);
  } catch {
    return `${(minor / 100).toFixed(2)} ${currency}`;
  }
}

/** "12,50", "12.50" or "12" (an optional currency sign around it) as minor units; null when it is no amount. */
export function toMinor(text: string): number | null {
  const clean = text.trim().replace(/\s|€|[A-Z]{3}|[$£¥]/g, "");
  if (!/^\d{1,7}([.,]\d{1,2})?$/.test(clean)) return null;
  return Math.round(Number(clean.replace(",", ".")) * 100);
}
