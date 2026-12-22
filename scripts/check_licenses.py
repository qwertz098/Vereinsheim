"""Every Python package installed for the server has an allowed licence (conventions, section 2: MIT, Apache-2.0,
BSD, ISC, Zlib). Run with the interpreter of the environment to check: `python scripts/check_licenses.py`.
The Dockerfile runs it against the image's environment; a failure stops the build.

`--docs` checks an environment that also has the documentation tools (dependency group `docs`). They only build the
help pages; the image holds the built HTML, styles and scripts of Material for MkDocs (MIT), never these packages.

`--path DIR` checks the packages in DIR instead of this interpreter's (the desktop app's, desktop/scripts/)."""

import re
import sys
from importlib.metadata import distributions

ALLOWED = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Zlib"}
CLASSIFIERS = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: zlib/libpng License": "Zlib",
}
ALIASES = {"MIT License": "MIT", "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0", "BSD": "BSD-3-Clause",
           "BSD License": "BSD-3-Clause", "Apache Software License": "Apache-2.0", "3-Clause BSD License": "BSD-3-Clause"}
# Checked by hand: packages whose metadata names no licence in a form this script reads. Keep the reason.
KNOWN: dict[str, str] = {
    # MIT-0: MIT without the attribution clause, more permissive than MIT; pulled in by cryptography. The same kind of
    # exception the owner accepted for MiniERP (scramp, MIT-0) on 2026-12-02 (docs/decisions.md, 2026-12-20).
    "cffi": "MIT-0",
}
# Licences outside the list that are accepted with a reason (docs/decisions.md, 2026-12-20).
ACCEPTED = {
    # PSF-2.0: Python's own permissive licence (typing_extensions, part of pydantic's base).
    "PSF-2.0",
    # MIT-CMU: Pillow (images in PDFs through ReportLab), a permissive MIT variant; accepted by Kristian for
    # Vereinsheim on 2026-12-20 as for MiniERP on 2026-12-02.
    "MIT-CMU",
}
# Build-only tools of the documentation site, accepted with --docs (checked; accepted by the owner, docs/decisions.md
# 2026-12-20, "Nur beim Bauen zulassen"): MPL-2.0 is a
# file-level copyleft that binds changes to these files only; they are used unchanged and never shipped.
BUILD_ONLY = {
    "certifi": "MPL-2.0",  # CA certificates for requests, via mkdocs-material
    "pathspec": "MPL-2.0",  # .gitignore-style patterns, via mkdocs
}
# Tools of the environment itself, not shipped as part of the server's code.
SKIP = {"pip", "setuptools", "wheel", "uv"}


def licences(dist) -> tuple[set[str], bool]:
    """The licences named in the metadata, and whether the package may be used under any one of them (an SPDX
    expression of the form "A OR B" without AND or parentheses). Unknown classifiers count as unknown licences."""
    meta = dist.metadata
    found: set[str] = set()
    choice = False
    expression = (meta.get("License-Expression") or "").strip()
    if expression:
        choice = " OR " in expression and " AND " not in expression and "(" not in expression
        found |= {p.strip() for p in re.split(r"\s+(?:OR|AND|WITH)\s+|[()]", expression) if p.strip()}
    for c in meta.get_all("Classifier") or []:
        if c.startswith("License :: ") and c != "License :: OSI Approved":
            found.add(CLASSIFIERS.get(c, c))
    text = (meta.get("License") or "").strip()
    if not found and text and "\n" not in text and len(text) < 60:
        found.add(ALIASES.get(text, text))
    return found, choice


def main() -> int:
    known = KNOWN | (BUILD_ONLY if "--docs" in sys.argv[1:] else {})
    problems = []
    count = 0
    args = sys.argv[1:]
    where = {"path": [args[args.index("--path") + 1]]} if "--path" in args else {}
    for dist in distributions(**where):
        name = (dist.metadata.get("Name") or "").lower()
        if not name or name in SKIP:
            continue
        count += 1
        if name in known:
            continue
        found, choice = licences(dist)
        allowed = ALLOWED | ACCEPTED
        ok = bool(found) and (found <= allowed or (choice and bool(found & allowed)))
        if not ok:
            problems.append(f"{name} {dist.version}: {', '.join(sorted(found)) or 'no licence found'}")
    if not count:
        problems.append("no packages found")
    if problems:
        print("licence check failed:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print(f"licence check: {count} Python packages, all allowed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
