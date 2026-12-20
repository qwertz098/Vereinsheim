// Every package the built web app ships (dependencies and theirs, not devDependencies) has an allowed licence
// (conventions §2: MIT, Apache-2.0, BSD, ISC, Zlib; fonts OFL-1.1).
import { existsSync, readFileSync } from "node:fs";

const ALLOWED = new Set(["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Zlib", "OFL-1.1"]);
const lock = JSON.parse(readFileSync(new URL("../package-lock.json", import.meta.url), "utf8"));
const problems = [];
let count = 0;
for (const [path, info] of Object.entries(lock.packages)) {
  if (!path || info.dev || info.devOptional) continue;
  const manifest = new URL(`../${path}/package.json`, import.meta.url);
  const license = info.license ?? (existsSync(manifest) ? JSON.parse(readFileSync(manifest, "utf8")).license : undefined);
  const ok = typeof license === "string" && license.replace(/[()]/g, "").split(/ OR /).some((l) => ALLOWED.has(l.trim()));
  count += 1;
  if (!ok) problems.push(`${path}: ${license ?? "no licence"}`);
}
if (problems.length) {
  console.error(`licence check failed:\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`licence check: ${count} runtime packages, all allowed.`);
