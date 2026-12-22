"""The backup file: what is in it and how it is encrypted. Pure file work, no database session, no settings; used by
`backup.py` (commands, schedule, restore) and the command line.

Content: a tar archive, gzip-compressed, with
- `db/vereinsheim.sqlite3`: a consistent snapshot of the database (SQLite's backup API; works while the app writes,
  WAL included); stored settings and the logo are in it
- `files/…`: the file store as it is on disk (encrypted with the data key, unless the server's club
  switched that off, app/fileencryption.py)
- `manifest.json` (last): format, app and schema version, time, size and SHA-256 of every part, files the database
  names but the folder lacks, and a probe that tells at restore whether VH_DATA_KEY fits.
The data key (VH_DATA_KEY) is never inside: without it the IBANs and encrypted files of a backup cannot be read.

Encryption (file ending `.vhbak`), streamed in chunks so a large file store never sits in memory:

    header  "VHBACKUP" | version 1 | kdf 1 (scrypt) | log2(N) | r | p | salt (16) | nonce prefix (7)    = 36 bytes
    chunks  length (4, big-endian) | AES-256-GCM ciphertext of up to 1 MiB plain text with its 16-byte tag

The key is scrypt(passphrase, salt, N, r, p) with 32 bytes. The nonce of chunk i is the prefix, i as 4 bytes
big-endian and a last-chunk flag (1 on the final chunk, else 0), so chunks cannot be reordered, dropped or cut off
unnoticed; the header is the associated data of every chunk. A file always ends with a final chunk (maybe empty).
Decrypting by hand without Vereinsheim: see docs/guide.md, "Backups" (a short Python script with `cryptography`).
"""

import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import struct
import tarfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import sqlitefile

MAGIC = b"VHBACKUP"
VERSION = 1
KDF_SCRYPT = 1
LOG2_N, R, P = 15, 8, 1
CHUNK = 1024 * 1024
HEADER = struct.Struct(">8sBBBBB16s7s")
FORMAT = "vereinsheim-backup"
FORMAT_VERSION = 1
DB_NAME = "db/vereinsheim.sqlite3"
GZIP_MAGIC = b"\x1f\x8b"
MAX_MANIFEST = 1024 * 1024
SCRYPT_MAXMEM = 256 * 1024 * 1024
DISK_RESERVE = 64 * 1024 * 1024  # left free when unpacking, so the database beside it can still write


class BackupFileError(Exception):
    """The file is no backup, damaged, or the passphrase is wrong (`code` names which, for i18n)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def derive_key(passphrase: str, salt: bytes, log2_n: int = LOG2_N, r: int = R, p: int = P) -> bytes:
    # parameters come from the file: refuse what would take more memory than allowed (scrypt needs 128·N·r·p)
    if not 10 <= log2_n <= 20 or not 1 <= r <= 32 or not 1 <= p <= 16 or 128 * 2**log2_n * r * p > SCRYPT_MAXMEM // 2:
        raise BackupFileError("backup_damaged", "unusual key parameters")
    try:
        return hashlib.scrypt(passphrase.encode(), salt=salt, n=2**log2_n, r=r, p=p, dklen=32, maxmem=SCRYPT_MAXMEM)
    except (ValueError, MemoryError) as exc:
        raise BackupFileError("backup_damaged", "key parameters") from exc


def _nonce(prefix: bytes, counter: int, last: bool) -> bytes:
    return prefix + struct.pack(">I", counter) + (b"\x01" if last else b"\x00")


class EncryptingWriter(io.RawIOBase):
    """A write-only file that encrypts what is written into `out` (see the module text). close() writes the final
    chunk; it does not close `out`."""

    def __init__(self, out: BinaryIO, passphrase: str):
        super().__init__()
        salt, self._prefix = secrets.token_bytes(16), secrets.token_bytes(7)
        self._header = HEADER.pack(MAGIC, VERSION, KDF_SCRYPT, LOG2_N, R, P, salt, self._prefix)
        self._aead = AESGCM(derive_key(passphrase, salt))
        self._out = out
        self._buffer = bytearray()
        self._counter = 0
        out.write(self._header)

    def writable(self) -> bool:
        return True

    def _emit(self, plain: bytes, last: bool) -> None:
        if self._counter >= 2**32 - 1:
            raise BackupFileError("backup_damaged", "file too large")
        sealed = self._aead.encrypt(_nonce(self._prefix, self._counter, last), plain, self._header)
        self._out.write(struct.pack(">I", len(sealed)) + sealed)
        self._counter += 1

    def write(self, data: Any) -> int:
        view = memoryview(data).cast("B")
        self._buffer += view
        while len(self._buffer) > CHUNK:  # keep at least a byte for the final chunk
            self._emit(bytes(self._buffer[:CHUNK]), last=False)
            del self._buffer[:CHUNK]
        return len(view)

    def close(self) -> None:
        if not self.closed:
            self._emit(bytes(self._buffer), last=True)
            self._buffer.clear()
        super().close()


def decrypt_chunks(src: BinaryIO, passphrase: str) -> Iterator[bytes]:
    """The plain text of an encrypted backup, chunk by chunk. Raises BackupFileError on a wrong passphrase, a
    damaged or cut-off file."""
    header = src.read(HEADER.size)
    if len(header) < HEADER.size or not header.startswith(MAGIC):
        raise BackupFileError("backup_not_encrypted" if header.startswith(GZIP_MAGIC) else "backup_not_a_backup")
    _, version, kdf, log2_n, r, p, salt, prefix = HEADER.unpack(header)
    if version != VERSION or kdf != KDF_SCRYPT:
        raise BackupFileError("backup_damaged", f"unknown format version {version}")
    aead = AESGCM(derive_key(passphrase, salt, log2_n, r, p))
    counter = 0
    while True:
        size_raw = src.read(4)
        if len(size_raw) < 4:
            raise BackupFileError("backup_damaged", "cut off")
        (size,) = struct.unpack(">I", size_raw)
        if size > CHUNK + 16:
            raise BackupFileError("backup_damaged", "chunk too large")
        sealed = src.read(size)
        if len(sealed) < size:
            raise BackupFileError("backup_damaged", "cut off")
        for last in (False, True):
            try:
                plain = aead.decrypt(_nonce(prefix, counter, last), sealed, header)
            except InvalidTag:
                continue
            break
        else:
            raise BackupFileError("backup_wrong_key" if counter == 0 else "backup_damaged")
        counter += 1
        yield plain
        if last:
            if src.read(1):
                raise BackupFileError("backup_damaged", "data after the end")
            return


class _ChunkReader(io.RawIOBase):
    """A readable file over an iterator of byte chunks (for tarfile's stream mode)."""

    def __init__(self, chunks: Iterator[bytes]):
        super().__init__()
        self._chunks = chunks
        self._buffer = b""

    def readable(self) -> bool:
        return True

    def readinto(self, target: Any) -> int:
        while not self._buffer:
            nxt = next(self._chunks, None)
            if nxt is None:
                return 0
            self._buffer = nxt
        view = memoryview(target).cast("B")
        n = min(len(view), len(self._buffer))
        view[:n] = self._buffer[:n]
        self._buffer = self._buffer[n:]
        return n


def is_encrypted(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(len(MAGIC)) == MAGIC


# --- the database snapshot --------------------------------------------------------------------------------------------

def private_file(path: Path) -> BinaryIO:
    """A new file only its owner may read (scratch copies hold personal data unencrypted)."""
    path.unlink(missing_ok=True)
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")


def snapshot(db_path: Path, target: Path) -> None:
    """A consistent copy of the live database at `target` (SQLite's online backup in one step: one read
    transaction, so concurrent writers neither block it for long nor show half a transaction)."""
    private_file(target).close()
    src = sqlite3.connect(sqlitefile.uri(db_path, "mode=ro"), uri=True, timeout=30)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")  # one self-contained file, no -wal beside it
    finally:
        dst.close()
        src.close()


def check_database(path: Path) -> tuple[int, str]:
    """(schema version, "ok" or the integrity problem) of a database file, opened read-only."""
    conn = sqlite3.connect(sqlitefile.uri(path, "mode=ro&immutable=1"), uri=True)
    try:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as exc:
        return 0, str(exc)
    finally:
        conn.close()
    return version, str(result)


# --- writing ----------------------------------------------------------------------------------------------------------

@dataclass
class Part:
    path: str
    size: int
    sha256: str


@dataclass
class Manifest:
    app_version: str
    schema_version: int
    created_at: str
    data_key_probe: str = ""  # a Fernet token of a fixed text: tells at restore whether VH_DATA_KEY fits
    # the data key(s) themselves, comma-separated: only in encrypted backups of the desktop app, whose user has no
    # .env to keep them in (backup.write_backup)
    data_key: str = ""
    parts: list[Part] = field(default_factory=list)
    missing_files: list[str] = field(default_factory=list)

    def to_json(self) -> bytes:
        return json.dumps({"format": FORMAT, "format_version": FORMAT_VERSION, "app_version": self.app_version,
                           "schema_version": self.schema_version, "created_at": self.created_at,
                           "data_key_probe": self.data_key_probe,
                           **({"data_key": self.data_key} if self.data_key else {}),
                           "parts": [p.__dict__ for p in self.parts], "missing_files": self.missing_files},
                          indent=1).encode()

    @classmethod
    def from_json(cls, raw: bytes) -> "Manifest":
        try:
            data = json.loads(raw)
            if data.get("format") != FORMAT:
                raise BackupFileError("backup_not_a_backup")
            if int(data.get("format_version", 0)) > FORMAT_VERSION:
                raise BackupFileError("backup_too_new")
            return cls(app_version=str(data["app_version"]), schema_version=int(data["schema_version"]),
                       created_at=str(data["created_at"]), data_key_probe=str(data.get("data_key_probe", "")),
                       data_key=str(data.get("data_key", "")),
                       parts=[Part(str(p["path"]), int(p["size"]), str(p["sha256"])) for p in data["parts"]],
                       missing_files=[str(x) for x in data.get("missing_files", [])])
        except (ValueError, KeyError, TypeError) as exc:
            raise BackupFileError("backup_damaged", "manifest unreadable") from exc


class _Hashing(io.RawIOBase):
    def __init__(self, src: BinaryIO):
        super().__init__()
        self._src = src
        self.sha = hashlib.sha256()

    def readable(self) -> bool:
        return True

    def readinto(self, target: Any) -> int:
        data = self._src.read(len(target))
        n = len(data)
        memoryview(target).cast("B")[:n] = data
        self.sha.update(data)
        return n


Progress = Callable[[int], None]  # bytes done so far


def write_archive(out: BinaryIO, db_file: Path, files_root: Path, manifest: Manifest,
                  progress: Progress | None = None, extra: dict[str, Path] | None = None) -> Manifest:
    """Write the tar.gz with the database snapshot `db_file`, every file under `files_root`, the files of `extra` (name
    in the archive, under db/) and the manifest."""
    done = 0
    with tarfile.open(fileobj=out, mode="w|gz", compresslevel=6) as tar:
        entries = [(DB_NAME, db_file), *(extra or {}).items()]
        if files_root.is_dir():
            for dirpath, dirnames, filenames in os.walk(files_root):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for name in sorted(filenames):
                    if name.endswith(".tmp"):
                        continue  # a file being written right now (filestore writes .tmp, then renames)
                    full = Path(dirpath) / name
                    if full.is_symlink():
                        continue  # the store writes no links; one pointing elsewhere is not the club's file
                    entries.append(("files/" + full.relative_to(files_root).as_posix(), full))
        for arcname, full in entries:
            try:
                with full.open("rb") as f:
                    size = os.fstat(f.fileno()).st_size
                    info = tarfile.TarInfo(arcname)
                    info.size, info.mtime, info.mode = size, int(os.fstat(f.fileno()).st_mtime), 0o600
                    hashing = _Hashing(f)
                    tar.addfile(info, hashing)
            except FileNotFoundError:
                continue  # deleted since the walk: its row is gone from the snapshot or reported as missing
            manifest.parts.append(Part(arcname, size, hashing.sha.hexdigest()))
            done += size
            if progress:
                progress(done)
        raw = manifest.to_json()
        info = tarfile.TarInfo("manifest.json")
        info.size, info.mode = len(raw), 0o600
        tar.addfile(info, io.BytesIO(raw))
    return manifest


# --- reading ----------------------------------------------------------------------------------------------------------

def _safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] not in ("db", "files"):
        raise BackupFileError("backup_damaged", f"unexpected entry {name!r}")
    return path


def open_plain(path: Path, passphrase: str | None) -> Iterator[bytes]:
    """The tar.gz bytes of a backup file, encrypted (needs the passphrase) or not."""
    with path.open("rb") as f:
        head = f.read(len(MAGIC))
        f.seek(0)
        if head == MAGIC:
            if not passphrase:
                raise BackupFileError("backup_key_missing")
            yield from decrypt_chunks(f, passphrase)
        elif head.startswith(GZIP_MAGIC):
            while chunk := f.read(CHUNK):
                yield chunk
        else:
            raise BackupFileError("backup_not_a_backup")


def extract(path: Path, passphrase: str | None, target: Path, progress: Progress | None = None,
            require_encrypted: bool = False) -> Manifest:
    """Unpack a backup into `target` and check every part against the manifest. Stops before the unpacked data
    would fill the disk. `require_encrypted`: refuse plain tar.gz files (only the command line takes those: an
    unencrypted file proves nothing about where it comes from)."""
    if require_encrypted and not is_encrypted(path):
        raise BackupFileError("backup_not_encrypted")
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    room = shutil.disk_usage(target).free - DISK_RESERVE
    seen: dict[str, tuple[int, str]] = {}
    manifest: Manifest | None = None
    done = 0
    try:
        with tarfile.open(fileobj=_ChunkReader(open_plain(path, passphrase)), mode="r|gz") as tar:
            for member in tar:
                if member.name == "manifest.json" and member.isfile():
                    if member.size > MAX_MANIFEST:
                        raise BackupFileError("backup_damaged", "manifest too large")
                    src = tar.extractfile(member)
                    manifest = Manifest.from_json(src.read(MAX_MANIFEST + 1) if src else b"")
                    continue
                if not member.isfile():
                    raise BackupFileError("backup_damaged", f"unexpected entry {member.name!r}")
                if done + member.size > room:
                    raise BackupFileError("backup_no_room")
                relative = _safe_member(member.name)
                dest = target.joinpath(*relative.parts)
                dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                src = tar.extractfile(member)
                sha = hashlib.sha256()
                size = 0
                with private_file(dest) as out:
                    while src is not None and (block := src.read(CHUNK)):
                        sha.update(block)
                        out.write(block)
                        size += len(block)
                seen[member.name] = (size, sha.hexdigest())
                done += size
                if progress:
                    progress(done)
    except (tarfile.TarError, EOFError, OSError) as exc:
        if isinstance(exc, FileNotFoundError) and not path.exists():
            raise
        raise BackupFileError("backup_damaged", str(exc)) from exc
    if manifest is None:
        raise BackupFileError("backup_damaged", "no manifest")
    expected = {p.path: (p.size, p.sha256) for p in manifest.parts}
    if expected != seen or DB_NAME not in seen:
        raise BackupFileError("backup_damaged", "parts do not match the manifest")
    return manifest


def sha256_of(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            sha.update(block)
    return sha.hexdigest()
