#!/usr/bin/env bash
# All checks before a push (Konventionen, section 8; CI runs by hand only). Needs uv and Node LTS.
#   ./ci.sh          backend, docs, frontend and the browser tests (e2e)
#   ./ci.sh e2e      only the browser tests (builds the web app first)
#   ./ci.sh update   raise every dependency to its newest version, then run everything
#   ./ci.sh image    everything, then build the images and check them (starts, health, no compiler inside; the VPN)
# The browser tests use the installed Google Chrome (E2E_CHROME names another one); about 20 s.
set -euo pipefail
cd "$(dirname "$0")"

e2e() {
  echo "== e2e"
  (cd backend && uv sync --frozen --quiet)
  (cd frontend && npm run e2e)
}

if [[ "${1:-}" == "e2e" ]]; then
  (cd frontend && npm ci --silent && npm run build)
  e2e
  exit 0
fi
if [[ "${1:-}" == "update" ]]; then
  echo "== update"
  python3 scripts/latest.py --update
fi
# throwaway environments, one per run (several worktrees may run at once)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

echo "== backend"
(
  cd backend
  uv sync --frozen --quiet
  uv run ruff check app tests
  uv run mypy
  uv run pytest -q -n auto   # pytest-xdist: one worker per core
  # licences of what the server ships (without the dev tools): a throwaway environment, like the image build
  UV_PROJECT_ENVIRONMENT="$tmp/server" uv sync --frozen --no-dev --quiet
  "$tmp/server/bin/python" ../scripts/check_licenses.py
)

echo "== docs"
(
  # the documentation site (Read the Docs, GitHub Pages, the app's help): the server's packages plus the group "docs",
  # as in the image; the API reference and the templates come from the server's code; --strict fails broken links
  cd backend
  UV_PROJECT_ENVIRONMENT="$tmp/docs" uv sync --frozen --no-dev --group docs --quiet
  "$tmp/docs/bin/python" ../scripts/check_licenses.py --docs
  "$tmp/docs/bin/python" ../scripts/build_docs.py
)
rm -rf "$tmp"

echo "== desktop"
if command -v cargo >/dev/null; then
  python3 scripts/check_crates.py
  # the window needs WebKitGTK to compile on Linux (docs/ops/desktop.md)
  if pkg-config --exists webkit2gtk-4.1 2>/dev/null; then
    (cd desktop/src-tauri && cargo test --locked --quiet && cargo clippy --locked --quiet -- -D warnings)
  else
    echo "WebKitGTK is missing: the window's own tests are skipped"
  fi
else
  echo "no cargo: the desktop window is not checked"
fi

echo "== frontend"
(
  cd frontend
  npm ci --silent
  npm run lint
  npm test
  npm run build   # includes the i18n and licence checks and the type check
)
e2e

if [[ "${1:-}" == "image" ]]; then
  echo "== image"
  docker build --pull -t vereinsheim-ci .
  scripts/smoke-image.sh vereinsheim-ci
  docker tag vereinsheim-ci local/vereinsheim-app:latest
  docker build --pull -t local/vereinsheim-vpn:latest vpn
  scripts/smoke-vpn.sh
fi

echo "== newest versions?"   # only a note: a release of today must not block a push
python3 scripts/latest.py || echo "could not ask the registries"
