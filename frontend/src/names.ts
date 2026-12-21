/** A name as typed for a confirmation: case, accents and spaces do not count, ß is ss (as the server compares:
 * Python's casefold, NFKD, combining marks dropped). */
export function fold(v: string): string {
  return v
    .toLowerCase()
    .replace(/ß/g, "ss")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");
}

export function sameName(typed: string, name: string): boolean {
  return fold(typed) !== "" && fold(typed) === fold(name);
}
