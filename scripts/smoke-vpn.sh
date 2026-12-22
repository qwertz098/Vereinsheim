#!/usr/bin/env bash
# The VPN with real containers and a real tunnel (.github/workflows/image.yml, before anything is pushed): invites a
# device on the command line, connects with it from another container and checks what it reaches and what it does not;
# then blocks it. Needs the images ${REGISTRY:-local}/vereinsheim-app and -vpn:${TAG:-latest}, and python3 for a key.
#   scripts/smoke-vpn.sh
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
client=vh-smoke-vpn-client
export COMPOSE_PROJECT_NAME=vh-smoke-vpn COMPOSE_FILE=compose.yaml:compose.vpn.yaml
# ".internal": Caddy makes its own certificate; the other ports and networks leave a running Vereinsheim alone
export VH_SITE=verein.internal VH_VPN_HOST=host.docker.internal VH_VPN_PORT=51829 VH_ADMIN_PORT=18443
export VH_EDGE_NET=172.31.240 VH_VPN_NET=172.31.244
cat > "$work/ports.yaml" <<'YAML'
services:
  app:
    environment:
      VH_DATA_KEY: ${SMOKE_KEY}
      VH_ADMIN_LOGIN: ci
      VH_ADMIN_PASSWORD: ci-password-123
  caddy:
    ports: !override []
YAML
COMPOSE_FILE="$COMPOSE_FILE:$work/ports.yaml"
SMOKE_KEY=$(python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
export SMOKE_KEY

finish() {
  code=$?
  [ $code -eq 0 ] || { docker compose logs --tail 40 || true; docker logs "$client" || true; }
  docker rm -f "$client" >/dev/null 2>&1 || true
  docker compose down -v >/dev/null 2>&1 || true
  rm -rf "$work"
  exit $code
}
trap finish EXIT
fail() { echo "FAILED: $1" >&2; exit 1; }

docker compose up -d --no-build --wait

docker compose exec -T app python -m app.cli vpn-invite "Smoke phone" ci > "$work/invitation"
grep -q "█" "$work/invitation" || fail "no QR code on the command line"
conf() { sed -n "s/^$1 = //p" "$work/invitation"; }
{
  echo "[Interface]"
  echo "PrivateKey = $(conf PrivateKey)"
  sed -n '/^\[Peer\]/,/^Endpoint/p' "$work/invitation"
} > "$work/wg.conf"

# the phone: the same tools from the VPN's image, in a network of its own
docker run -d --name "$client" --cap-add NET_ADMIN --device /dev/net/tun --add-host host.docker.internal:host-gateway \
  --no-healthcheck --entrypoint sh "${REGISTRY:-local}/vereinsheim-vpn:${TAG:-latest}" -c "sleep 600" >/dev/null
docker cp -q "$work/wg.conf" "$client:/tmp/wg.conf"
docker exec "$client" sh -ec "
  ip link add wg0 type wireguard 2>/dev/null || wireguard-go wg0 2>/dev/null
  wg setconf wg0 /tmp/wg.conf
  ip addr add $(conf Address) dev wg0
  ip link set mtu 1280 up dev wg0
  ip route add 10.13.13.0/24 dev wg0
  ip route add 172.31.240.0/20 dev wg0" # what a curious device would try: the server's own networks
# let the device send there too; the server must refuse it, not the device
docker exec "$client" sh -c "wg set wg0 peer '$(conf PublicKey)' allowed-ips 10.13.13.0/24,172.31.240.0/20"

on_phone() { docker exec "$client" "$@"; }
site="verein.internal"
answers() { on_phone wget -q -T 5 --no-check-certificate -O - --header "Host: $site${2:-}" "$1" 2>/dev/null; }
name() { on_phone timeout 4 nslookup "-type=$1" "$2" 10.13.13.1 2>&1 | sed 1,3d || true; }  # without the server's own lines

for _ in $(seq 15); do name a "$site" | grep -q "10\.13\.13\.1$" && break; sleep 1; done
name a "$site" | grep -q "10\.13\.13\.1$" || fail "the club's name does not lead into the VPN"
name aaaa "$site" | grep -Eq "^Address|timed out|SERVFAIL" && fail "the club's name has an address past the VPN"
name a app | grep -q "NXDOMAIN" || fail "the VPN names the server's containers"
# through the tunnel: TLS needs the name, so the device's hosts file has it like its name server would say
on_phone sh -c "echo '10.13.13.1 $site' >> /etc/hosts"
answers "https://$site:18443/api/v1/auth/setup" | grep -q "{" || fail "the administration does not answer through the VPN"
answers "https://$site/api/v1/public/club/look" | grep -q "{" || fail "the public site does not answer through the VPN"
for target in 172.31.244.2:8443 172.31.244.1:22 172.31.240.2:8443 10.13.13.1:8443; do
  on_phone nc -z -w 2 "${target%:*}" "${target#*:}" 2>/dev/null && fail "$target can be reached through the VPN"
done

# blocked: cut off within seconds, although the tunnel was open
docker compose exec -T app python - <<'PY'
import app.config, app.db as db
from app.vpn import core
from app.vpn.models import VpnDevice
from sqlalchemy import select
db.open_db(app.config.settings().db_path)
with db.session(write=True) as s:
    s.scalars(select(VpnDevice)).one().blocked = True
PY
sleep 4
answers "https://$site:18443/api/v1/auth/setup" | grep -q "{" && fail "a blocked device still gets in"
echo "the VPN works: invited, connected, kept to the administration, blocked"
