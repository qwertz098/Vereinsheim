#!/usr/bin/env bash
# All checks before a push (Konventionen, section 8; CI runs by hand only). Needs uv and Node LTS.
#   ./ci.sh          backend, docs, frontend and the browser tests (e2e)
#   ./ci.sh e2e      only the browser tests (builds the web app first)
#   ./ci.sh image    everything, then build the image and check it (starts, health, no compiler inside)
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
  docker build -t vereinsheim-ci .
  if docker run --rm --entrypoint sh vereinsheim-ci -c 'command -v gcc cc node npm uv' ; then
    echo "build tools found in the runtime image" >&2
    exit 1
  fi
  id=$(docker run -d -e VH_DEV=1 -e VH_ADMIN_LOGIN=ci -e VH_ADMIN_PASSWORD=ci-password-123 vereinsheim-ci)
  trap 'docker rm -f "$id" >/dev/null' EXIT  # replaces the clean-up above; $tmp is gone by now
  for _ in $(seq 30); do
    if docker exec "$id" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" 2>/dev/null; then
      echo "image starts and answers /health"
      exit 0
    fi
    sleep 1
  done
  docker logs "$id"
  exit 1
fi
