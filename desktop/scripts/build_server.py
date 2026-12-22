#!/usr/bin/env python3
"""Put together the server the desktop app starts (desktop/src-tauri/server, shipped as a resource of the app):

    server/python/   a relocatable CPython (python-build-standalone) with the packages of backend/uv.lock
    server/app/      backend/app
    server/THIRD_PARTY_RUST.txt   the licences of the crates in the window
    server/web/      the built web app (frontend/dist) with the help in web/help

    python3 desktop/scripts/build_server.py [--target x86_64-pc-windows-msvc]

Needs uv and cargo, and the web app built before (cd frontend && npm ci && npm run build). The target may be another
system than this one: only ready-made wheels are installed. The Python is the newest one of the newest
python-build-standalone release (no pins, conventions section 2); its SHA-256 is checked against the release's own list.

Licences: the packages are those of the image (scripts/check_licenses.py runs over them). From the Python distribution
the modules go that link libraries outside the allowed licences or that a server does not need (REMOVE)."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "desktop" / "src-tauri" / "server"
RELEASES = "https://github.com/astral-sh/python-build-standalone/releases"
LATEST = "https://raw.githubusercontent.com/astral-sh/python-build-standalone/latest-release/latest-release.json"
TARGETS = {
    "x86_64-pc-windows-msvc": "x86_64-pc-windows-msvc",
    "x86_64-unknown-linux-gnu": "x86_64-manylinux_2_28",
    "aarch64-apple-darwin": "aarch64-apple-darwin",
}  # no Intel Mac: cryptography has no wheels for it any more


def this_system() -> str:
    if os.name == "nt":
        return "x86_64-pc-windows-msvc"
    if sys.platform == "darwin":
        return "aarch64-apple-darwin"
    return "x86_64-unknown-linux-gnu"


# extension modules: Tcl/Tk, ncurses, readline (GPL where it is GNU's), Berkeley DB/gdbm, bzip2 (licence not listed)
REMOVE = ("_tkinter", "_curses", "_curses_panel", "readline", "_dbm", "_gdbm", "_bz2", "_test", "_xxtest", "xx")
REMOVE_FOLDERS = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data")
REMOVE_BESIDE = ("include", "share", "tcl", "Scripts", "libs", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                 "lib/tdbc*", "lib/libtcl*", "lib/libtk*", "lib/libncurses*", "lib/pkgconfig", "DLLs/tcl*", "DLLs/tk*",
                 "DLLs/libtommath*", "DLLs/zlib1.dll.txt")


def log(text: str) -> None:
    print(f"[build_server] {text}", flush=True)


def get(url: str) -> bytes:
    with urllib.request.urlopen(url) as r:  # noqa: S310 (https addresses from this file)
        return r.read()


def newest_python(target: str) -> tuple[str, bytes]:
    """(file name, archive) of the newest stable CPython in the newest release."""
    tag = json.loads(get(LATEST))["tag"]
    sums = dict(reversed(line.split()) for line in get(f"{RELEASES}/download/{tag}/SHA256SUMS").decode().splitlines())
    pattern = re.compile(rf"cpython-(\d+)\.(\d+)\.(\d+)\+{tag}-{re.escape(target)}-install_only_stripped\.tar\.gz")
    found = {tuple(map(int, m.groups())): name for name in sums if (m := pattern.fullmatch(name))}
    if not found:
        raise SystemExit(f"release {tag} has no Python for {target}")
    name = found[max(found)]
    archive = get(f"{RELEASES}/download/{tag}/{name.replace('+', '%2B')}")
    if hashlib.sha256(archive).hexdigest() != sums[name]:
        raise SystemExit(f"{name}: the SHA-256 is not the one of the release")
    return name, archive


def folders(python: Path) -> tuple[Path, Path]:
    """(standard library, extension modules)"""
    if (python / "Lib").is_dir():
        return python / "Lib", python / "DLLs"
    lib = next(p for p in (python / "lib").glob("python3.*") if p.is_dir())
    return lib, lib / "lib-dynload"


def remove(path: Path) -> None:
    shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


def prune(python: Path) -> None:
    lib, modules = folders(python)
    for name in REMOVE_FOLDERS:
        if (lib / name).exists():
            remove(lib / name)
    for pattern in REMOVE_BESIDE:
        for path in list(python.glob(pattern)):
            remove(path)
    for path in list(modules.iterdir()):
        if path.name.split(".")[0].startswith(REMOVE):
            remove(path)
    for name in ("pip", "setuptools"):
        for path in list((lib / "site-packages").glob(f"{name}*")):
            remove(path)


def install(python: Path, version: str, target: str) -> None:
    lib, _ = folders(python)
    with tempfile.TemporaryDirectory() as tmp:
        wanted = Path(tmp) / "requirements.txt"
        subprocess.run(["uv", "export", "--frozen", "--no-dev", "--quiet", "--output-file", str(wanted)],
                       cwd=ROOT / "backend", check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["uv", "pip", "install", "--quiet", "--require-hashes", "--only-binary", ":all:",
                        "--python-platform", TARGETS[target], "--python-version", version,
                        "--target", str(lib / "site-packages"), "-r", str(wanted)], check=True)
    for path in list((lib / "site-packages").glob("bin")):
        remove(path)  # scripts with the build machine's paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--target", choices=TARGETS, default=this_system())
    a = parser.parse_args()
    web = ROOT / "frontend" / "dist"
    if not (web / "index.html").is_file():
        raise SystemExit("frontend/dist is missing: cd frontend && npm ci && npm run build")
    for path in OUT.iterdir():
        if path.name != ".gitkeep":
            remove(path)
    name, archive = newest_python(a.target)
    log(name)
    with tempfile.NamedTemporaryFile(suffix=".tar.gz") as f:
        f.write(archive)
        f.flush()
        f.seek(0)
        with tarfile.open(fileobj=f) as tar:
            tar.extractall(OUT, filter="data")
    python = OUT / "python"
    version = ".".join(name.split("-")[1].split("+")[0].split(".")[:2])
    prune(python)
    install(python, version, a.target)
    lib, _ = folders(python)
    # the same check as in the image, over the packages installed here (read by this Python)
    subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "check_licenses.py"), "--path",
                    str(lib / "site-packages")], check=True)
    shutil.copytree(ROOT / "backend" / "app", OUT / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(web, OUT / "web")
    subprocess.run(["uv", "run", "--frozen", "--no-dev", "--group", "docs", "--isolated", "python",
                    str(ROOT / "scripts" / "build_docs.py"), "--in-app", str(OUT / "web" / "help")],
                   cwd=ROOT / "backend", check=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "check_crates.py"), "--notices",
                    str(OUT / "THIRD_PARTY_RUST.txt")], check=True)
    (OUT / "BUNDLE.json").write_text(json.dumps({"python": name, "target": a.target}, indent=1) + "\n")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file() and not p.is_symlink())
    log(f"done: {size / 1e6:.0f} MB in {OUT}")


if __name__ == "__main__":
    main()
