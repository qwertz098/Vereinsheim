#!/usr/bin/env python3
"""Are the dependencies on their newest versions? (Konventionen, section 2: no pins, no old versions)

  scripts/latest.py            lists what is behind; exit code 0, so a release of today never blocks a push
  scripts/latest.py --update   raises both lockfiles and the lower bounds in package.json, majors included

After --update run ./ci.sh. If something breaks, adapt the code or replace the package; never go back to an old
version. Standard library only; needs uv, npm and git.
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


def run(*args: str, cwd: Path = ROOT) -> str:
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(args)} failed:\n{done.stdout}{done.stderr}")
    return done.stdout + done.stderr


def npm_behind() -> dict[str, tuple[str, str]]:
    """Direct npm packages whose locked version is not the newest: name -> (locked, newest)."""
    manifest = json.loads((FRONTEND / "package.json").read_text())
    locked = json.loads((FRONTEND / "package-lock.json").read_text())["packages"]
    behind = {}
    for name, spec in {**manifest["dependencies"], **manifest["devDependencies"]}.items():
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
    path = FRONTEND / "package.json"
    text = path.read_text()
    for name, (_, newest) in npm_behind().items():
        text = re.sub(rf'("{re.escape(name)}": "(?:npm:[^"]+@)?\^)[^"]+"', rf'\g<1>{newest}"', text)
    path.write_text(text)
    run("npm", "install", "--package-lock-only", "--ignore-scripts", cwd=FRONTEND)
    run("npm", "update", "--package-lock-only", "--ignore-scripts", cwd=FRONTEND)


def main() -> None:
    if "--update" in sys.argv:
        update()
    lines = [f"npm: {n} {have} -> {new}" for n, (have, new) in npm_behind().items()]
    lines += [f"python: {line}" for line in python_behind()]
    lines += [f"action: {line} (edit the workflow)" for line in actions_behind()]
    print("\n".join(lines) if lines else "All dependencies are on their newest versions.")


if __name__ == "__main__":
    main()
