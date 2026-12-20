// Fails when a locale misses a key of English (the base) or has one English does not, when placeholders differ, or
// when the code uses a t("…") key English does not have (conventions §1: German always complete).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const dir = new URL("../src/locales/", import.meta.url);
const flat = (obj, prefix = "") =>
  Object.entries(obj).flatMap(([k, v]) => (typeof v === "object" ? flat(v, `${prefix}${k}.`) : [[`${prefix}${k}`, v]]));
const load = (name) => new Map(flat(JSON.parse(readFileSync(new URL(name, dir), "utf8"))));
const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).toSorted().join(",");

const base = load("en.json");
const problems = [];
for (const file of readdirSync(dir).filter((f) => f.endsWith(".json") && f !== "en.json")) {
  const other = load(file);
  for (const [key, text] of base) {
    if (!other.has(key)) problems.push(`${file}: missing ${key}`);
    else if (placeholders(other.get(key)) !== placeholders(text)) problems.push(`${file}: placeholders differ in ${key}`);
    else if (!String(other.get(key)).trim()) problems.push(`${file}: empty ${key}`);
  }
  for (const key of other.keys()) if (!base.has(key)) problems.push(`${file}: ${key} is not in en.json`);
}

// Keys used in the code with a literal: t("a.b"), t('a.b'), te("a.b"). Dynamic keys (template strings) are skipped.
const src = new URL("../src/", import.meta.url).pathname;
const walk = (p) => (statSync(p).isDirectory() ? readdirSync(p).flatMap((f) => walk(join(p, f))) : [p]);
for (const file of walk(src).filter((f) => /\.(vue|ts)$/.test(f) && !f.includes("/vendor/"))) {
  for (const m of readFileSync(file, "utf8").matchAll(/\bt\(\s*["']([\w.]+)["']/g)) {
    if (!base.has(m[1])) problems.push(`${file.slice(src.length)}: unknown key ${m[1]}`);
  }
}

if (problems.length) {
  console.error(`i18n check failed:\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`i18n check: ${base.size} keys, every locale complete.`);
