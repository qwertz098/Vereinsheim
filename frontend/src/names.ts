/** A name as typed for a confirmation: case, accents and spaces do not count (the server compares the same way). */
export function sameName(typed: string, name: string): boolean {
  const norm = (v: string) =>
    v.normalize("NFKD").replace(/\p{M}/gu, "").toLocaleLowerCase().split(/\s+/).filter(Boolean).join(" ");
  return norm(typed) !== "" && norm(typed) === norm(name);
}
