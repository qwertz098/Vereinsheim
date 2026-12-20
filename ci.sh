#!/usr/bin/env bash
# All checks before a push (Konventionen, section 8; CI runs by hand only). Needs uv and Node LTS.
#   ./ci.sh          backend and frontend
#   ./ci.sh image    also build the image and check it (starts, health, no compiler inside)
set -euo pipefail
cd "$(dirname "$0")"

echo "== backend"
(
  cd backend
  uv sync --frozen --quiet
  uv run ruff check app tests
  uv run mypy
  uv run pytest -q
  # licences of what the server ships (without the dev tools): a throwaway environment, like the image build
  rm -rf /tmp/vereinsheim-licences
  UV_PROJECT_ENVIRONMENT=/tmp/vereinsheim-licences uv sync --frozen --no-dev --quiet
  /tmp/vereinsheim-licences/bin/python ../scripts/check_licenses.py
)

echo "== docs"
(
  # the documentation site (Read the Docs, GitHub Pages, the app's help) in the same throwaway environment: the API
  # reference and the templates come from the server's code; --strict makes broken links fail
  cd backend
  uv pip install --quiet --python /tmp/vereinsheim-licences/bin/python -r ../docs/requirements.txt
  /tmp/vereinsheim-licences/bin/python ../scripts/check_licenses.py --docs
  /tmp/vereinsheim-licences/bin/python ../scripts/build_docs.py
)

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
  trap 'docker rm -f "$id" >/dev/null' EXIT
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
