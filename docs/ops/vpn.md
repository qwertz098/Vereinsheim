# VPN

Optional: the club's own VPN (WireGuard) as a container beside Vereinsheim. With it, invited people reach the administration from anywhere, although it stays closed to the internet. The board invites with a QR code and blocks an access in the app: [Settings › VPN](../guide/settings.md#vpn). Without the container everything works as before, and a WireGuard you run yourself keeps working ([Installation](installation.md#wireguard-or-lan-for-the-administration)).

## Requirements

- A server with a name that leads to it from the internet (`VH_SITE`), or another name or address for the VPN (`VH_VPN_HOST`).
- One **UDP** port open to the internet: `51820`. At home or in the clubhouse, forward it in the router to the server; at a hosting provider, open it in the provider's firewall. It answers nobody without a valid key.
- Linux with WireGuard in the kernel (every current distribution). Where the kernel has none, as on some NAS, the container uses WireGuard's slower program; the device `/dev/net/tun` must be there.

## Switching it on

1. In `.env`:

    ```sh
    COMPOSE_FILE=compose.yaml:compose.vpn.yaml
    VH_ADMIN_URL=https://<VH_SITE>:8443/admin
    ```

    (Windows: `;` instead of `:`; with the mail server or Docs name those files too.) `VH_ADMIN_BIND` stays `127.0.0.1`, or the LAN address if the administration is also used in the club's LAN: the VPN reaches Caddy inside Docker. With published images or your own registry, copy `compose.vpn.yaml` next to `compose.yaml`.
2. `docker compose up -d` (a server that builds itself: `docker compose up -d --build`). `docker compose ps` shows the container `vpn` as *healthy*.
3. The first access, while nobody reaches the administration yet:

    ```sh
    docker compose exec app python -m app.cli vpn-invite "Anna's phone"
    ```

    shows the QR code in the terminal (make the window large enough) and the same as text, for a computer. With a login behind the name the access belongs to that account.
4. Scan the code with the WireGuard app, switch the connection on, open `VH_ADMIN_URL`, create the first administrator. Everybody else is invited in the app. Give the first access its account there too (*Settings › VPN*), so that it ends with it.

## What goes through the tunnel

| | |
|---|---|
| Reachable | `VH_SITE` with the public site and the administration, nothing else: no other container, no other computer in the server's network, no other device in the VPN |
| Other traffic of the device | goes its own way, past the VPN |
| Names | while the VPN is on, the device asks the VPN's name server. It answers `VH_SITE` with the address inside the VPN and passes every other question on to the server's name servers. It keeps no log |
| What is stored | per access the account, the device's name, its public key, and when it last connected. The private key is only in the QR code |

The app writes who may connect into the volume `vpn-config`; the container applies a change within about two seconds and reports into `vpn-state`. An access also rests while its account is disabled or has no role, and goes with the account.

## Settings

| Setting | Default | Note |
|---|---|---|
| `VH_VPN_HOST` | `VH_SITE` | name or address in the QR codes |
| `VH_VPN_PORT` | `51820` | UDP port on the server, also in the QR codes |
| `VH_VPN_BIND` | `0.0.0.0` | address the port listens on |
| `VH_VPN_CLIENTS` | `10.13.13` | addresses inside the VPN (first three numbers) |
| `VH_VPN_NET` | `172.31.254` | private network between the VPN and Caddy; change only if it collides |

After a change of the first, second or fourth, make new QR codes: the old ones hold the old values. If you narrow `VH_ADMIN_NETS`, keep `172.31.254.0/24` in it: Caddy sees everybody from the VPN under the container's address there.

## Backups

The server's key and the accesses are part of Vereinsheim's backup (the key encrypted with `VH_DATA_KEY`). A restore on the running server keeps the accesses as they are now, so nobody is shut out and whoever is blocked stays blocked. On a **new server**, restore the backup on the command line before making any access there ([Data, keys and backups](data.md)): then the QR codes handed out before work again, provided the name in them leads to the new server.

## When it does not work

- **The app says “not yet” although WireGuard is on:** WireGuard shows no error when nothing answers. Check that the UDP port is open and forwarded, and that `VH_SITE` leads to this server from outside. Try with mobile data, not in the club's Wi-Fi.
- **WireGuard is connected, but the page does not open:** reload after a minute (browsers remember the address of before). “Private DNS” (Android) and “secure DNS” (browsers) with a fixed provider go past the VPN's name server: set them to automatic or off.
- **The page opens, but says the administration is not reachable here:** it was opened without the port: use the address in `VH_ADMIN_URL`.
- **`docker compose logs vpn`** says when the container cannot make its tunnel.
