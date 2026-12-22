"""Encryption of sensitive fields (IBANs) with the data key(s) from VH_DATA_KEY.

The first key encrypts; every key listed can decrypt, so a new key is put first and the old one stays behind it until
`reencrypt` has run over all rows.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from .config import settings


@cache
def _fernet(keys: tuple[str, ...]) -> MultiFernet:
    return MultiFernet([Fernet(k.encode()) for k in keys])


_EXTRA: ContextVar[tuple[str, ...]] = ContextVar("vh_extra_keys", default=())


@contextmanager
def extra_keys(keys: tuple[str, ...]) -> Iterator[None]:
    """Within the block these keys can decrypt too (a restored backup that brought its own key)."""
    token = _EXTRA.set(keys)
    try:
        yield
    finally:
        _EXTRA.reset(token)


def _current() -> MultiFernet:
    return _fernet(settings().data_keys + _EXTRA.get())


def encrypt(text: str) -> str:
    return _current().encrypt(text.encode()).decode() if text else ""


def decrypt(token: str) -> str:
    """The plain text; raises InvalidToken if none of the keys fits (a wrong or lost VH_DATA_KEY)."""
    return _current().decrypt(token.encode()).decode() if token else ""


def reencrypt(token: str) -> str:
    """The same text, encrypted with the first key (for changing the key)."""
    return _current().rotate(token.encode()).decode() if token else ""


def encrypt_bytes(data: bytes) -> bytes:
    return _current().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _current().decrypt(token)


__all__ = ["InvalidToken", "decrypt", "decrypt_bytes", "encrypt", "encrypt_bytes", "extra_keys", "reencrypt"]
