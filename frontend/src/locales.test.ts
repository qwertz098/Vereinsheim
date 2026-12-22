// Every text compiles: vue-i18n compiles a message only when it is shown, so a bare "@" or "{" breaks the page that
// shows it, not the build. Write them as {'@'}.
import { baseCompile } from "@intlify/message-compiler";
import { expect, it } from "vitest";

import de from "./locales/de.json";
import deDu from "./locales/de-du.json";
import en from "./locales/en.json";

function broken(node: unknown, path: string, out: string[]): string[] {
  if (typeof node === "string") {
    const errors: string[] = [];
    baseCompile(node, { onError: (e) => errors.push(e.message) });
    if (errors.length) out.push(`${path}: ${node}`);
  } else for (const [key, value] of Object.entries(node as object)) broken(value, `${path}.${key}`, out);
  return out;
}

it("has no message that fails to compile", () => {
  expect([...broken(en, "en", []), ...broken(de, "de", []), ...broken(deDu, "de@du", [])]).toEqual([]);
});
