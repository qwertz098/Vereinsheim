// Fails when a locale misses a key of English (the base) or has one English does not, when placeholders differ, or
// when the code uses a t("…") key English does not have (conventions §1: German always complete).
//
// Address form (Du/Sie, decisions 2026-12-21 "Individueller Touch"): German texts of the pages members, parents and
// coaches see (the portal's pages, the coach page, the website: every file those pages import) are formal in de.json;
// de-du.json holds the informal variant of each that differs (an overlay, merged over de.json when the club chooses
// Du). Each such text says no "du" in de.json, its variant says no "Sie", a text that says "Sie" has a variant, and
// the overlay holds only keys of de.json with the same placeholders. Admin pages are not affected.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

const dir = new URL("../src/locales/", import.meta.url);
const flat = (obj, prefix = "") =>
  Object.entries(obj).flatMap(([k, v]) => (typeof v === "object" ? flat(v, `${prefix}${k}.`) : [[`${prefix}${k}`, v]]));
const load = (name) => new Map(flat(JSON.parse(readFileSync(new URL(name, dir), "utf8"))));
const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).toSorted().join(",");
const OVERLAYS = ["de-du.json", "en-desktop.json", "de-desktop.json"];

const base = load("en.json");
const problems = [];
for (const file of readdirSync(dir).filter((f) => f.endsWith(".json") && f !== "en.json" && !OVERLAYS.includes(f))) {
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

// --- what the desktop app says otherwise (i18n.ts, setDesktop): the same texts in every language, none of them left over;
// a placeholder may go (there is one account, so no "by whom"), none may come ---
const desktop = Object.fromEntries(["en", "de"].map((lang) => [lang, load(`${lang}-desktop.json`)]));
for (const [lang, texts] of Object.entries(desktop)) {
  const file = `${lang}-desktop.json`;
  const own = load(`${lang}.json`);
  for (const key of desktop.en.keys()) if (!texts.has(key)) problems.push(`${file}: missing ${key}`);
  for (const [key, text] of texts) {
    if (!own.has(key)) problems.push(`${file}: ${key} is not in ${lang}.json`);
    else if (own.get(key) === text) problems.push(`${file}: ${key} is the same as in ${lang}.json`);
    else if (placeholders(text).split(",").some((p) => p && !placeholders(own.get(key)).split(",").includes(p)))
      problems.push(`${file}: a placeholder too many in ${key}`);
    if (!desktop.en.has(key)) problems.push(`${file}: ${key} is not in en-desktop.json`);
  }
}

// --- the address form of member-facing German texts ---
const de = load("de.json");
const du = load("de-du.json");
// laid over each other the desktop's text would win, whatever the club chose
for (const key of desktop.de.keys()) if (du.has(key)) problems.push(`de-desktop.json: ${key} is also in de-du.json`);
for (const [key, text] of du) {
  if (!de.has(key)) problems.push(`de-du.json: ${key} is not in de.json`);
  else if (placeholders(de.get(key)) !== placeholders(text)) problems.push(`de-du.json: placeholders differ in ${key}`);
  else if (de.get(key) === text) problems.push(`de-du.json: ${key} is the same as in de.json`);
}
// the files of the pages members see: the entries and everything they import
const ENTRIES = ["views/public/JoinView.vue", "views/public/ConsentView.vue", "views/public/CancelView.vue",
  "views/public/MailPasswordView.vue", "views/public/UnsubscribeView.vue", "views/public/TermsView.vue", "views/public/FeedbackView.vue",
  "views/helper/HelperView.vue", "views/my/MyApp.vue",
  "views/coach/CoachApp.vue", "views/site/SiteLayout.vue", "views/site/SiteView.vue", "components/PublicFrame.vue"];
const IGNORED = /\/(i18n|api|session|router)\.ts$/;
const seen = new Set();
const visit = (file) => {
  if (seen.has(file) || IGNORED.test(file)) return;
  seen.add(file);
  for (const m of readFileSync(file, "utf8").matchAll(/(?:import|from)\s*\(?\s*["'](\.[^"']+)["']/g)) {
    const p = resolve(dirname(file), m[1]);
    const found = [p, `${p}.ts`, `${p}.vue`, join(p, "index.ts")].find((c) => /\.(ts|vue)$/.test(c) && existsSync(c));
    if (found) visit(found);
  }
};
for (const entry of ENTRIES) visit(join(src, entry));
const used = new Set();
const prefixes = new Set();
for (const file of seen) {
  const text = readFileSync(file, "utf8");
  for (const m of text.matchAll(/\bt[ec]?\(\s*["']([\w.]+)["']/g)) used.add(m[1]);
  for (const m of text.matchAll(/\bt[ec]?\(\s*`([\w.]+)\$\{/g)) prefixes.add(m[1]);
  for (const m of text.matchAll(/["'`]((?:[a-zA-Z]+\.)+[a-zA-Z]+)["'`]/g)) if (de.has(m[1])) used.add(m[1]);
}
const DU = /\b(du|dein\w*|dich|dir|Du|Dein\w*|Dich|Dir)\b|(^|[.:!?;]\s+)(Tipp: Leg|Gib|Wähle|Öffne|Melde|Tippe|Trag|Füg|Lade|Klicke|Prüfe|Sende|Nimm|Halte|Lies|Frag|Wende|Scanne|Zahle|Bezahle|Überweise|Bitte ihn)\b/;
const SIE = /\b(Sie|Ihnen|Ihr\w*)\b/;
// member-facing texts where "Sie" or "Ihr…" means "she/they/its" (none so far); key -> reason
const NOT_ADDRESSING = {};
let memberFacing = 0;
for (const [key, text] of de) {
  if (!used.has(key) && ![...prefixes].some((p) => key.startsWith(p))) continue;
  memberFacing += 1;
  if (DU.test(text)) problems.push(`de.json: ${key} is read by members and says du (formal in de.json, du in de-du.json)`);
  if (SIE.test(text) && !du.has(key) && !(key in NOT_ADDRESSING)) problems.push(`de-du.json: ${key} says Sie and has no informal variant`);
  if (du.has(key) && SIE.test(du.get(key))) problems.push(`de-du.json: ${key} says Sie`);
}

if (problems.length) {
  console.error(`i18n check failed:\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`i18n check: ${base.size} keys, every locale complete; ${memberFacing} German texts members read, ${du.size} with an informal variant.`);
