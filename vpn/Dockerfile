# The club's VPN (compose.vpn.yaml): WireGuard with a name server of its own, so phones reach the administration under
# the club's address. Its programs (WireGuard tools, nftables: GPL-2.0; wireguard-go: MIT; CoreDNS: Apache-2.0) are
# separate programs in a container of their own (plan, "Abhängigkeiten und Lizenzen"); Vereinsheim only writes a file for them.
FROM alpine:latest
# wireguard-go: for servers whose kernel has no WireGuard (some NAS)
RUN apk add --no-cache coredns nftables wireguard-go wireguard-tools-wg \
 # the app (user 10001, group of its own) writes config, this container (root without extra powers) reads it by the
 # group; both images make the folders alike, because the volume takes them from the container that comes first
 && mkdir -p /vpn/config /vpn/state && chown 10001:0 /vpn/config && chmod 2750 /vpn/config
COPY run.sh /usr/local/bin/vpn
# alive: the loop in run.sh wrote its state within the last minute
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD ["sh", "-c", "test $(($(date +%s) - $(sed -n 's/^at //p' /vpn/state/status))) -lt 60"]
CMD ["vpn"]
