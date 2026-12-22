"""No old versions written down (Konventionen, section 2; Kristian 2026-12-21: "immer möglichst latest")."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Tags that follow a major version instead of "latest", each because stored data or configuration depends on it.
MAJOR_ONLY = {
    "caddy:2-alpine",  # Caddyfile format
    "stalwartlabs/stalwart:v1",  # mail store and management API
}


def test_python_manifest_has_lower_bounds_only():
    data = tomllib.loads((ROOT / "backend/pyproject.toml").read_text())
    wanted = [*data["project"]["dependencies"], *(d for g in data["dependency-groups"].values() for d in g)]
    assert wanted
    for spec in wanted:
        assert not re.search(r"==|~=|<|!=", spec.split(";")[0]), f"pinned or capped: {spec}"
    assert "<" not in data["project"]["requires-python"]


def test_npm_manifest_has_open_ranges_only():
    for folder in ("frontend", "desktop"):
        data = json.loads((ROOT / folder / "package.json").read_text())
        for name, spec in {**data.get("dependencies", {}), **data["devDependencies"]}.items():
            assert re.fullmatch(r"(npm:.+@)?\^\d+\.\d+\.\d+", spec), f"pinned: {name} {spec}"


def test_cargo_manifest_has_open_ranges_only():
    data = tomllib.loads((ROOT / "desktop/src-tauri/Cargo.toml").read_text())
    for name, spec in {**data["dependencies"], **data["build-dependencies"]}.items():
        version = spec if isinstance(spec, str) else spec["version"]
        assert re.fullmatch(r"\d+(\.\d+)*", version), f"pinned: {name} {version}"


def test_images_follow_moving_tags():
    files = [ROOT / "Dockerfile", ROOT / "vpn/Dockerfile", *ROOT.glob("compose*.yaml")]
    images = {m for f in files for m in re.findall(r"(?:^FROM (?:--platform=\S+ )?|image: |--from=)([\w./-]+:[\w.-]+)",
                                                   f.read_text(), re.M)}
    # (the own image, ${REGISTRY}/…, is not matched)
    assert {"python:3-slim", "node:lts-alpine", "ghcr.io/astral-sh/uv:latest"} <= images
    for image in images - MAJOR_ONLY:
        tag = image.rsplit(":", 1)[1]
        assert tag in ("latest", "3-slim", "lts-alpine"), f"old version written down: {image}"
