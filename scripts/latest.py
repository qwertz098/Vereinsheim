#!/usr/bin/env python3
"""Are the dependencies on their newest versions? (Konventionen, section 2: no pins, no old versions)

  scripts/latest.py            lists what is behind; exit code 0, so a release of today never blocks a push
  scripts/latest.py --update   raises the lockfiles and the lower bounds in package.json, majors included

After --update run ./ci.sh. If something breaks, adapt the code or replace the package; never go back to an old
version. Standard library only; needs uv, npm and git, and cargo for the
desktop window (left out where it is missing).
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"
DESKTOP = ROOT / "desktop"


def run(*args: str, cwd: Path = ROOT) -> str:
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(args)} failed:\n{done.stdout}{done.stderr}")
    return done.stdout + done.stderr


def npm_behind(folder: Path) -> dict[str, tuple[str, str]]:
    """Direct npm packages whose locked version is not the newest: name -> (locked, newest)."""
    manifest = json.loads((folder / "package.json").read_text())
    locked = json.loads((folder / "package-lock.json").read_text())["packages"]
    behind = {}
    for name, spec in {**manifest.get("dependencies", {}), **manifest["devDependencies"]}.items():
        alias = re.match(r"npm:(.+)@[^@]+$", spec)
        newest = json.loads(run("npm", "view", alias[1] if alias else name, "version", "--json"))
        have = locked[f"node_modules/{name}"]["version"]
        if have != newest:
            behind[name] = (have, newest)
    return behind


def python_behind() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("pyproject.toml", "uv.lock"):
            shutil.copy(BACKEND / name, tmp)
        out = run("uv", "lock", "--upgrade", cwd=Path(tmp))
    return [line.removeprefix("Updated ") for line in out.splitlines() if line.startswith("Updated ")]


def crates_behind() -> list[str]:
    if not shutil.which("cargo"):
        return []
    out = run("cargo", "update", "--dry-run", "--verbose", "--manifest-path", str(DESKTOP / "src-tauri" / "Cargo.toml"))
    lines = [line.split() for line in out.splitlines() if " -> " in line]
    return [" ".join(words[1:]) for words in lines if words[0] == "Updating"]


def actions_behind() -> list[str]:
    used = set()
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        used |= set(re.findall(r"uses: ([\w.-]+/[\w.-]+)@v([\d.]+)", workflow.read_text()))
    behind = []
    for action, have in sorted(used):
        tags = run("git", "ls-remote", "--tags", f"https://github.com/{action}")
        versions = [tuple(map(int, v.split("."))) for v in re.findall(r"refs/tags/v(\d+(?:\.\d+)*)$", tags, re.M)]
        newest = max(versions)
        mine = tuple(map(int, have.split(".")))
        if newest[:len(mine)] != mine:
            behind.append(f"{action} v{have} -> v{'.'.join(map(str, newest))}")
    return behind


def update() -> None:
    run("uv", "lock", "--upgrade", cwd=BACKEND)
    for folder in (FRONTEND, DESKTOP):
        path = folder / "package.json"
        text = path.read_text()
        for name, (_, newest) in npm_behind(folder).items():
            text = re.sub(rf'("{re.escape(name)}": "(?:npm:[^"]+@)?\^)[^"]+"', rf'\g<1>{newest}"', text)
        path.write_text(text)
        run("npm", "install", "--package-lock-only", "--ignore-scripts", cwd=folder)
        run("npm", "update", "--package-lock-only", "--ignore-scripts", cwd=folder)
    if shutil.which("cargo"):
        run("cargo", "update", "--manifest-path", str(DESKTOP / "src-tauri" / "Cargo.toml"))


def main() -> None:
    if "--update" in sys.argv:
        update()
    lines = [f"npm: {n} {have} -> {new}" for d in (FRONTEND, DESKTOP) for n, (have, new) in npm_behind(d).items()]
    lines += [f"python: {line}" for line in python_behind()]
    lines += [f"crate: {line}" for line in crates_behind()]
    lines += [f"action: {line} (edit the workflow)" for line in actions_behind()]
    print("\n".join(lines) if lines else "All dependencies are on their newest versions.")


if __name__ == "__main__":
    main()
