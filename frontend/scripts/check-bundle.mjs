// Fails when what every visitor loads first grows too big (after `vite build`): the entry script with everything it
// imports statically. The website, the sign-up form and the coach's page on a phone load it too, so texts and pages of
// the administration belong into files of their own (src/i18n.ts, src/router.ts: import()).
import { readFileSync } from "node:fs";
import { join } from "node:path";

const LIMIT_KB = 250;
const dist = join(import.meta.dirname, "..", process.argv[2] ?? "dist");
const read = (path) => readFileSync(join(dist, path), "utf8");

// index.html names the entry script and, as modulepreload, every chunk the entry imports statically
const files = [...read("index.html").matchAll(/(?:src|href)="\/(assets\/[^"]+\.js)"/g)].map((m) => m[1]);
if (!files.length) throw new Error("dist/index.html names no script");
const kb = files.reduce((sum, file) => sum + Buffer.byteLength(read(file)), 0) / 1000;
if (kb > LIMIT_KB) {
  console.error(`bundle check failed: the first page load needs ${kb.toFixed(0)} kB of scripts (${files.join(", ")}), at most ${LIMIT_KB} kB`);
  process.exit(1);
}
console.log(`bundle check: ${kb.toFixed(0)} kB of scripts at the first page load (at most ${LIMIT_KB} kB).`);
