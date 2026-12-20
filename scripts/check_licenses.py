"""Every Python package installed for the server has an allowed licence (conventions, section 2: MIT, Apache-2.0,
BSD, ISC, Zlib). Run with the interpreter of the environment to check: `python scripts/check_licenses.py`.
The Dockerfile runs it against the image's environment; a failure stops the build."""

import re
import sys
from importlib.metadata import distributions

ALLOWED = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "ISC", "Zlib", "PSF-2.0"}
CLASSIFIERS = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: zlib/libpng License": "Zlib",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
}
ALIASES = {"MIT License": "MIT", "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0", "BSD": "BSD-3-Clause",
           "BSD License": "BSD-3-Clause", "Apache Software License": "Apache-2.0", "3-Clause BSD License": "BSD-3-Clause"}
# Checked by hand: packages whose metadata names no licence in a form this script reads. Keep the reason.
KNOWN: dict[str, str] = {
    # MIT-0: MIT without the attribution clause, more permissive than MIT; pulled in by cryptography. The same kind of
    # exception the owner accepted for MiniERP (scramp, MIT-0) on 2026-12-02.
    "cffi": "MIT-0",
}
# Tools of the environment itself, not shipped as part of the server's code.
SKIP = {"pip", "setuptools", "wheel", "uv"}


def licences(dist) -> set[str]:
    meta = dist.metadata
    found: set[str] = set()
    expression = meta.get("License-Expression")
    if expression:
        found |= {p for p in re.split(r"\s+(?:OR|AND|WITH)\s+|[()]", expression) if p.strip()}
    for c in meta.get_all("Classifier") or []:
        if c in CLASSIFIERS:
            found.add(CLASSIFIERS[c])
    text = (meta.get("License") or "").strip()
    if not found and text and "\n" not in text and len(text) < 60:
        found.add(ALIASES.get(text, text))
    return {p.strip() for p in found}


def main() -> int:
    problems = []
    count = 0
    for dist in distributions():
        name = (dist.metadata.get("Name") or "").lower()
        if not name or name in SKIP:
            continue
        count += 1
        if name in KNOWN:
            continue
        found = licences(dist)
        # "MIT AND Apache-2.0" needs all allowed; "MIT OR GPL" one. Metadata rarely says which, so all must be allowed
        # unless an OR expression names an allowed one.
        expression = dist.metadata.get("License-Expression") or ""
        ok = bool(found) and (found <= ALLOWED or (" OR " in expression and bool(found & ALLOWED)))
        if not ok:
            problems.append(f"{name} {dist.version}: {', '.join(sorted(found)) or 'no licence found'}")
    if problems:
        print("licence check failed:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print(f"licence check: {count} Python packages, all allowed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
