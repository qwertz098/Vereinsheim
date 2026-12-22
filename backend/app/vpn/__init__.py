"""The club's VPN (decisions 2026-12-22, compose.vpn.yaml, docs/ops/vpn.md): the board invites an account's phone or
computer with a QR code and blocks an access (Settings › VPN). Without the container nothing here does anything.

WireGuard runs in a container of its own (vpn/run.sh). The app decides who gets in and writes that as one file into a
shared volume; the container applies it within two seconds and writes back what is in effect and when each access was
last here. Neither calls the other.

- `schema.py`, `models.py`: the table `vpn_device` (one row per access: public key and number, never a private key)
- `core.py`: keys, the container's file and state, inviting
- `admin.py`: the commands; the command line has `vpn-invite` for the very first access (cli.py)
"""
