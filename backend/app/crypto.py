"""Encryption of sensitive fields (IBANs) with the data key(s) from VH_DATA_KEY.

The first key encrypts; every key listed can decrypt, so a new key is put first and the old one stays behind it until
`reencrypt` has run over all rows.
"""

from functools import cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from .config import settings


@cache
def _fernet(keys: tuple[str, ...]) -> MultiFernet:
    return MultiFernet([Fernet(k.encode()) for k in keys])


def _current() -> MultiFernet:
    return _fernet(settings().data_keys)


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


__all__ = ["InvalidToken", "decrypt", "decrypt_bytes", "encrypt", "encrypt_bytes", "reencrypt"]
