#!/bin/sh
# The VPN of the club (compose.vpn.yaml). Who gets in is decided in the app (Settings › VPN): it writes
# /vpn/config/wg0.conf (its server key and one [Peer] per access), this script applies every change within two seconds
# and says in /vpn/state/status what is in effect and when each peer was last here. No connection is logged.
#
# Peers reach exactly this: Caddy (80, 443 and the administration's port) and the name server, which answers the club's
# host name with the VPN's own address and asks the server's name servers for everything else. Nothing else is
# forwarded, neither to the server's networks nor from peer to peer.
set -eu
: "${VH_SITE:?}" "${VH_VPN_CLIENTS:?}" "${VH_VPN_CADDY:?}" "${VH_ADMIN_PORT:?}"

server="$VH_VPN_CLIENTS.1"
wanted=/vpn/config/wg0.conf  # written by the app
active=/run/wg0.conf         # the copy in effect
status=/vpn/state/status

umask 077  # the copy holds the server's key

ip link add wg0 type wireguard 2>/dev/null || {
  echo "this kernel has no WireGuard, using wireguard-go"
  wireguard-go wg0 2>/dev/null  # it only advertises the kernel's; a failure ends the script
}
ip addr add "$server/24" dev wg0
ip link set mtu 1280 up dev wg0  # fits through every mobile network

nft -f - <<RULES
table inet vpn {
  chain input {
    type filter hook input priority filter; policy drop;
    ct state established,related accept
    iifname "lo" accept
    iifname "wg0" ip daddr $server meta l4proto { tcp, udp } th dport 53 accept
    iifname "wg0" ip daddr $server icmp type echo-request accept
    iifname != "wg0" udp dport 51820 accept
  }
  chain forward {
    type filter hook forward priority filter; policy drop;
    ct state established,related accept
    iifname "wg0" ip daddr $VH_VPN_CADDY ct status dnat accept
  }
  chain to_caddy {
    type nat hook prerouting priority dstnat;
    iifname "wg0" ip daddr $server tcp dport $VH_ADMIN_PORT dnat ip to $VH_VPN_CADDY:8443
    iifname "wg0" ip daddr $server tcp dport { 80, 443 } dnat ip to $VH_VPN_CADDY
  }
  chain from_here {
    type nat hook postrouting priority srcnat;
    iifname "wg0" ip daddr $VH_VPN_CADDY masquerade
  }
}
RULES

# The club's name leads into the VPN, whatever kind of address is asked for: with the server's public IPv6 address as
# well, browsers would go past the VPN and find no administration there. Names below it (mail.…, www.…) and all others
# come from the server's name servers; names without a dot are the server's own containers and nobody's business.
# No "errors" and no "log": a failed question would stand in the container's log with the name the phone asked for.
name=$(echo "$VH_SITE" | sed 's/\./\\./g')
cat > /run/Corefile <<DNS
. {
  bind $server
  template IN A . {
    match "(?i)^$name\.\$"
    answer "{{ .Name }} 5 IN A $server"
    fallthrough
  }
  template ANY ANY . {
    match "(?i)^$name\.\$"
    rcode NOERROR
    fallthrough
  }
  template ANY ANY . {
    match "^[^.]+\.\$"
    rcode NXDOMAIN
    fallthrough
  }
  cache 300
  forward . /etc/resolv.conf
}
DNS
chmod 755 /run && chmod 644 /run/Corefile
su -s /bin/sh nobody -c "exec coredns -quiet -conf /run/Corefile" &
dns=$!

applied=""

apply() {
  cp "$wanted" "$active.new"
  mv "$active.new" "$active"
  if wg syncconf wg0 "$active"; then
    applied=$(sha256sum "$active" | cut -d" " -f1)
  fi
}

write_status() {
  before=/dev/null
  [ -f "$status" ] && before=$status
  {
    echo "at $(date +%s)"
    echo "conf $applied"
    # WireGuard forgets the times when the container starts anew: then the ones of before stay
    wg show wg0 latest-handshakes | awk '
      FILENAME != "-" { if ($1 == "peer") old[$2] = $3; next }
      { print "peer", $1, ($2 > 0 ? $2 : old[$1] + 0) }' "$before" -
  } > "$status.new"
  chmod 644 "$status.new"  # the app reads it as another user
  mv "$status.new" "$status"
}

round=0
while :; do
  # (kill -0 may not ask about a process of "nobody")
  grep -qs "^State:.[^ZX]" "/proc/$dns/status" || { echo "the name server stopped" >&2; exit 1; }
  if [ -f "$wanted" ] && ! cmp -s "$wanted" "$active"; then
    apply
    round=0
  fi
  [ $((round % 5)) -eq 0 ] && write_status
  round=$((round + 1))
  sleep 2
done
