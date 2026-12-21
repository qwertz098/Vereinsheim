#!/usr/bin/env bash
# All checks before a push (Konventionen, section 8; CI runs by hand only). Needs uv and Node LTS.
#   ./ci.sh          backend and frontend
#   ./ci.sh image    also build the image and check it (starts, health, no compiler inside)
set -euo pipefail
cd "$(dirname "$0")"
# throwaway environments, one per run (several worktrees may run at once)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

echo "== backend"
(
  cd backend
  uv sync --frozen --quiet
  uv run ruff check app tests
  uv run mypy
  uv run pytest -q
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
