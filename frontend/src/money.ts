// Money: cents on the server, euros in fields and on screen.
export function euros(cents: number, locale: string): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency: "EUR" }).format(cents / 100);
}

/** "12,50", "12.50" or "12" as cents; null when it is no amount. */
export function toCents(text: string): number | null {
  const clean = text.trim().replace(/\s|€/g, "");
  if (!/^\d+([.,]\d{1,2})?$/.test(clean)) return null;
  return Math.round(Number(clean.replace(",", ".")) * 100);
}

export function fromCents(cents: number): string {
  return (cents / 100).toFixed(2);
}
