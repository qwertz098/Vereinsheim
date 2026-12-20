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

    @property
    def db_path(self) -> Path:
        return self.data_dir / "vereinsheim.sqlite3"

    @property
    def backup_dir(self) -> Path:
        return self.backup_dir_env or self.data_dir / "backups"

    @property
    def secure_cookies(self) -> bool:
        return not self.dev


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


def load() -> Settings:
    """Read the environment. Raises ConfigError with a message for the operator."""
    dev = _flag("VH_DEV")
    web = os.environ.get("VH_WEB_DIR", "").strip()
    return Settings(
        dev=dev,
        data_keys=_data_keys(os.environ.get("VH_DATA_KEY", ""), dev),
        data_dir=Path(os.environ.get("VH_DATA_DIR", "data" if dev else "/data")),
        web_dir=Path(web) if web else None,
        admin_nets=_nets(os.environ.get("VH_ADMIN_NETS", DEFAULT_ADMIN_NETS)),
        public_url=os.environ.get("VH_PUBLIC_URL", "").strip().rstrip("/"),
        admin_url=os.environ.get("VH_ADMIN_URL", "").strip(),
        timezone=_timezone(os.environ.get("VH_TIMEZONE", "").strip() or "Europe/Berlin"),
        admin_login=os.environ.get("VH_ADMIN_LOGIN", "").strip(),
        admin_password=_admin_password(os.environ.get("VH_ADMIN_PASSWORD", "")),
        consent_prefill=_flag("VH_CONSENT_PREFILL") if os.environ.get("VH_CONSENT_PREFILL", "").strip() else None,
        untrusted_nets=_nets(os.environ.get("VH_UNTRUSTED_NETS", "")),
        backup_dir_env=Path(os.environ["VH_BACKUP_DIR"].strip()) if os.environ.get("VH_BACKUP_DIR", "").strip()
        else None,
    )


@cache
def settings() -> Settings:
    return load()
