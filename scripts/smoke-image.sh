#!/usr/bin/env bash
# Smoke check of a built image (./ci.sh image and .github/workflows/image.yml): no build tools inside, and it starts
# and answers /health within 30 s.
#   scripts/smoke-image.sh <image>
set -euo pipefail
image="${1:?usage: scripts/smoke-image.sh <image>}"
if docker run --rm --entrypoint sh "$image" -c 'command -v gcc cc node npm uv'; then
  echo "build tools found in the runtime image" >&2
  exit 1
fi
id=$(docker run -d -e VH_DEV=1 -e VH_ADMIN_LOGIN=ci -e VH_ADMIN_PASSWORD=ci-password-123 "$image")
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
