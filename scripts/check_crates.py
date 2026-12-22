#!/usr/bin/env python3
"""Licences of the desktop app's Rust crates (conventions, section 2), read with `cargo metadata` from Cargo.lock.

  scripts/check_crates.py                 every crate has an allowed licence; exit code 1 otherwise
  scripts/check_crates.py --notices FILE  also write the licence texts of all crates into FILE (shipped with the app)
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Zlib"}
# Accepted by Kristian for the desktop app of Docs (its docs/decisions.md, 2026-12-11 and 2026-12-12), taken over here
# (docs/decisions.md, 2026-12-22): MPL-2.0 for crates used unchanged, Unicode-3.0 for the data of the Unicode crates.
ACCEPTED = {"MPL-2.0", "Unicode-3.0", "Apache-2.0 WITH LLVM-exception"}
TEXTS = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|COPYRIGHT)", re.IGNORECASE)


def allowed(expression: str) -> bool:
    """An SPDX expression: AND needs every part, OR one of them. Cargo's old "A/B" means OR."""
    tokens = re.findall(r"[()]|[^\s()]+", re.sub(r"\s*/\s*", " OR ", expression)) + [""]
    pos = 0

    def take() -> str:
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def one() -> bool:
        name = take()
        if name == "(":
            ok = either()
            take()
            return ok
        if tokens[pos] == "WITH":
            take()
            name = f"{name} WITH {take()}"
        return name in ALLOWED | ACCEPTED

    def every() -> bool:
        ok = one()
        while tokens[pos] == "AND":
            take()
            ok = one() and ok
        return ok

    def either() -> bool:
        ok = every()
        while tokens[pos] == "OR":
            take()
            ok = every() or ok
        return ok

    return either()


def main() -> int:
    done = subprocess.run(["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path",
                           str(ROOT / "desktop" / "src-tauri" / "Cargo.toml")], capture_output=True, text=True)
    if done.returncode:
        print(done.stderr, file=sys.stderr)
        return 1
    crates = [p for p in json.loads(done.stdout)["packages"] if p["source"]]
    bad = [f"{p['name']} {p['version']}: {p['license']}" for p in crates if not allowed(p["license"] or "none")]
    if bad:
        print("licence check failed:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    print(f"licence check: {len(crates)} Rust crates, all allowed.")
    if "--notices" in sys.argv[1:]:
        parts = ["Rust crates in the desktop app of Vereinsheim, with their licences.\n"]
        for p in sorted(crates, key=lambda p: (p["name"], p["version"])):
            parts.append(f"\n{'=' * 80}\n{p['name']} {p['version']} – {p['license']}\n{p.get('repository') or ''}\n")
            for f in sorted(Path(p["manifest_path"]).parent.iterdir()):
                if f.is_file() and TEXTS.match(f.name) and f.suffix != ".rs":
                    parts.append(f"\n--- {f.name}\n{f.read_text(encoding='utf-8', errors='replace')}\n")
        Path(sys.argv[sys.argv.index("--notices") + 1]).write_text("".join(parts), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
