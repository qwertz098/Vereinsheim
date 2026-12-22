"""Settings from environment variables (conventions, section 3). Every key is listed in `.env.example`.

Vereinsheim refuses to start without its own data key (`VH_DATA_KEY`, encrypts IBANs), except in development mode
(`VH_DEV=1`), where a missing one is made up for this run only and a warning is logged. Sign-in sessions, API tokens
and personal links are random tokens stored as SHA-256 hashes, so they need no server secret.
"""

import ipaddress
import logging
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cryptography.fernet import Fernet

from . import localdata

log = logging.getLogger("vereinsheim")

# Private and local networks: the LAN, the WireGuard network of the stack and this machine. The administration with
# bank data answers only to these (plan: "Nur über VPN").
MIN_PASSWORD = 10
DEFAULT_ADMIN_NETS = "127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7"


class ConfigError(Exception):
    """A setting is missing or wrong; the message says what to do."""


@dataclass(frozen=True)
class Settings:
    dev: bool
    data_keys: tuple[str, ...]
    data_dir: Path
    web_dir: Path | None
    admin_nets: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    public_url: str
    admin_url: str
    timezone: str
    admin_login: str
    admin_password: str
    # VH_CONSENT_PREFILL: show members their earlier answers on a confirmation link; set, it decides instead of the
    # stored portal setting (None: the setting decides)
    consent_prefill: bool | None = None
    # VH_UNTRUSTED_NETS: networks that never reach the administration, even inside VH_ADMIN_NETS (the mail
    # container's network, compose.mail.yaml)
    untrusted_nets: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = ()
    # VH_BACKUP_DIR: where the nightly backups go (a mounted NAS path, for example); default <data>/backups
    backup_dir_env: Path | None = None
    # VH_DEMO: the public demo club (docs/ops/demo.md): the administration opens without password as the demo board,
    # nothing leaves the server, the database is reset to the seeded club. Refused on a database with real data.
    demo: bool = False
    demo_lang: str = "de"  # VH_DEMO_LANG: language of the seeded club
    demo_reset_at: str = "03:30"  # VH_DEMO_RESET_AT: daily reset, club time (VH_TIMEZONE)
    demo_reset_hours: int = 0  # VH_DEMO_RESET_HOURS: reset also this many hours after the last one (0: only daily)
    demo_max_body: int = 2_000_000  # VH_DEMO_MAX_BODY: largest request body in demo mode (bytes)
    # VH_LOCAL: the desktop app (app/desktop.py, app/local.py): one computer, one person with every
    # right, no Caddy, no public site
    local: bool = False
    # VH_SHARED_DIR: the desktop app's folder for several computers, as picked in its menu (app/shared)
    shared_dir: Path | None = None
    # VH_VPN_DIR: the folder shared with the VPN's container (compose.vpn.yaml, app/vpn); None: no VPN
    vpn_dir: Path | None = None
    vpn_endpoint: str = ""  # VH_VPN_ENDPOINT: host:port where phones reach it
    vpn_clients: str = "10.13.13"  # VH_VPN_CLIENTS: the first three numbers of the addresses in the VPN
    demo_max_data_mb: int = 200  # VH_DEMO_MAX_DATA_MB: above this the demo takes no more changes until its reset

    @property
    def db_path(self) -> Path:
        return self.data_dir / "vereinsheim.sqlite3"

    @property
    def backup_dir(self) -> Path:
        return self.backup_dir_env or self.data_dir / "backups"

    @property
    def secure_cookies(self) -> bool:
        return not (self.dev or self.local)  # plain http on 127.0.0.1


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _nets(raw: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    out = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(ipaddress.ip_network(part, strict=False))
        except ValueError as exc:
            raise ConfigError(f"VH_ADMIN_NETS: '{part}' is not a network (e.g. 10.13.13.0/24).") from exc
    return tuple(out)


def _data_keys(raw: str, dev: bool) -> tuple[str, ...]:
    keys = tuple(k.strip() for k in raw.split(",") if k.strip())
    if not keys:
        if not dev:
            raise ConfigError(
                "VH_DATA_KEY is missing. It encrypts IBANs. Create one with "
                "`python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"` "
                "and keep a copy outside the server: without it the stored IBANs cannot be read."
            )
        log.warning("VH_DEV=1 without VH_DATA_KEY: IBANs are encrypted with a key that is gone after this run.")
        return (Fernet.generate_key().decode(),)
    for k in keys:
        try:
            Fernet(k.encode())
        except ValueError as exc:
            raise ConfigError("VH_DATA_KEY: every key must be a Fernet key (44 characters, URL-safe base64).") from exc
    return keys


def _local_keys(data_dir: Path) -> tuple[str, ...]:
    try:
        return _data_keys(",".join(localdata.keys(data_dir, data_dir / "vereinsheim.sqlite3")), dev=False)
    except localdata.KeyMissing as exc:
        raise ConfigError(f"The key file {exc} is missing. Without it the stored bank data cannot be read. Put it "
                          "back, or move the data folder away and restore a backup.") from exc


def _admin_password(value: str) -> str:
    if value and len(value) < MIN_PASSWORD:
        raise ConfigError(f"VH_ADMIN_PASSWORD needs at least {MIN_PASSWORD} characters.")
    return value


def _timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigError(f"VH_TIMEZONE: '{name}' is not a time zone (e.g. Europe/Berlin).") from exc
    return name


def _vpn_clients(value: str) -> str:
    try:
        if not ipaddress.IPv4Network(f"{value}.0/24").is_private:
            raise ValueError
    except ValueError as exc:
        raise ConfigError(f"VH_VPN_CLIENTS: '{value}' is not the start of a private network (e.g. 10.13.13).") from exc
    return value


def _open_to_all(nets: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...], demo: bool) -> None:
    if not demo and any(n.prefixlen == 0 for n in nets):
        raise ConfigError("VH_ADMIN_NETS opens the administration to every address; that is only allowed for the "
                          "demo (VH_DEMO=1, docs/ops/demo.md).")


def _demo_lang(value: str) -> str:
    if value not in ("de", "en"):
        raise ConfigError("VH_DEMO_LANG must be de or en.")
    return value


def _reset_at(value: str) -> str:
    try:
        hour, minute = (int(x) for x in value.split(":"))
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError
    except ValueError as exc:
        raise ConfigError(f"VH_DEMO_RESET_AT: '{value}' is not a time of day (e.g. 03:30).") from exc
    return f"{hour:02d}:{minute:02d}"


def _int(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError as exc:
        raise ConfigError(f"{name} must be a whole number.") from exc
    if not low <= value <= high:
        raise ConfigError(f"{name} must lie between {low} and {high}.")
    return value


def load() -> Settings:
    """Read the environment. Raises ConfigError with a message for the operator."""
    dev = _flag("VH_DEV")
    web = os.environ.get("VH_WEB_DIR", "").strip()
    demo = _flag("VH_DEMO")
    local = _flag("VH_LOCAL")
    if local and demo:
        raise ConfigError("VH_LOCAL (the desktop app) and VH_DEMO (the public demo) exclude each other.")
    nets = _nets("127.0.0.0/8" if local else os.environ.get("VH_ADMIN_NETS", DEFAULT_ADMIN_NETS))
    _open_to_all(nets, demo)
    data_dir = Path(os.environ.get("VH_DATA_DIR", "data" if dev else "/data"))
    return Settings(
        dev=dev,
        data_keys=_local_keys(data_dir) if local else _data_keys(os.environ.get("VH_DATA_KEY", ""), dev),
        data_dir=data_dir,
        web_dir=Path(web) if web else None,
        admin_nets=nets,
        # nobody reaches a page on this computer from outside
        public_url="" if local else os.environ.get("VH_PUBLIC_URL", "").strip().rstrip("/"),
        admin_url=os.environ.get("VH_ADMIN_URL", "").strip(),
        timezone=_timezone(os.environ.get("VH_TIMEZONE", "").strip() or "Europe/Berlin"),
        admin_login=os.environ.get("VH_ADMIN_LOGIN", "").strip(),
        admin_password=_admin_password(os.environ.get("VH_ADMIN_PASSWORD", "")),
        consent_prefill=_flag("VH_CONSENT_PREFILL") if os.environ.get("VH_CONSENT_PREFILL", "").strip() else None,
        untrusted_nets=_nets(os.environ.get("VH_UNTRUSTED_NETS", "")),
        # the demo keeps its backups in its own volume, which its reset clears (never a NAS of a real club)
        backup_dir_env=Path(os.environ["VH_BACKUP_DIR"].strip())
        if os.environ.get("VH_BACKUP_DIR", "").strip() and not demo else None,
        demo=demo,
        local=local,
        shared_dir=Path(os.environ["VH_SHARED_DIR"]) if local and os.environ.get("VH_SHARED_DIR") else None,
        vpn_dir=Path(os.environ["VH_VPN_DIR"].strip())
        if os.environ.get("VH_VPN_DIR", "").strip() and not (demo or local) else None,
        vpn_endpoint=os.environ.get("VH_VPN_ENDPOINT", "").strip(),
        vpn_clients=_vpn_clients(os.environ.get("VH_VPN_CLIENTS", "").strip() or "10.13.13"),
        demo_lang=_demo_lang(os.environ.get("VH_DEMO_LANG", "").strip() or "de"),
        demo_reset_at=_reset_at(os.environ.get("VH_DEMO_RESET_AT", "").strip() or "03:30"),
        demo_reset_hours=_int("VH_DEMO_RESET_HOURS", 0, 0, 168),
        demo_max_body=_int("VH_DEMO_MAX_BODY", 2_000_000, 10_000, 25_000_000),
        demo_max_data_mb=_int("VH_DEMO_MAX_DATA_MB", 200, 20, 100_000),
    )


@cache
def settings() -> Settings:
    return load()
