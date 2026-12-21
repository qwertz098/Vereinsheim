"""Copies of the encrypted backups in a Git repository (GitHub, Gitea, any Git server), with dulwich (Apache-2.0),
so no git program ships with the image (GPL; conventions: GPL only as a separate container).

Layout of the repository (branch `vereinsheim-backup` by default):

    README.md                       what this is and how to restore
    backups/<name>.vhbak            one file per backup, the same bytes as in the backup folder
    backups/<name>.vhbak.part000…   a backup over 50 MB in parts (Git hosts refuse single files over 100 MB)

Every push writes **one commit without a parent** that holds exactly the backups the folder keeps, and moves the
branch there (a forced push; Kristian, 2026-12-20: "Ja, ohne Historie"). Encrypted files do not compress against each
other, so a history of all nights would grow by one full backup a day without end; this way the repository holds what
the folder holds. Only backups the remote does not have yet are sent (same bytes, same Git object ids), and a first
push of a large folder goes in steps of at most 1 GB of new data.

Because a forced push replaces what is there, it is refused unless the branch is where our last push left it (or
missing), and when the number of backups dropped to less than half of the last push; the person confirms "replace
the branch" for either (`force`). The branch must not be protected against forced pushes.

SSH: a deploy key made by Vereinsheim (Ed25519; the public half goes into the repository's settings with write
access) and the `ssh` program of the image (OpenSSH, BSD licence). The server's host key is trusted on first use and
kept in <data>/.ssh/known_hosts; its fingerprint is shown after a test. HTTPS: user name and access token.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from dulwich.client import GitClient, default_urllib3_manager, get_transport_and_path
from dulwich.objects import Blob, Commit, ObjectID, ShaFile, Tree
from dulwich.pack import UnpackedObject, full_unpacked_object
from dulwich.refs import Ref

from . import demoguard

PART = 50 * 1024 * 1024
STEP = 1024 * 1024 * 1024  # new data per push at most (hosts limit one push to about 2 GB)
DEADLINE = 3 * 3600  # seconds a whole push may take
SHRINK = 0.5  # fewer than half the backups of the last push: ask first
README = """# Vereinsheim backups

Encrypted backups of a Vereinsheim installation, pushed every night. Each push replaces the branch with one commit
that holds the backups kept at the time (no history on purpose: encrypted files would make it grow without end).

A file `*.vhbak` is one complete backup; files ending in `.part000`, `.part001` … are one backup in parts: join them
in order (`cat name.vhbak.part* > name.vhbak`). To restore, see the Vereinsheim guide, section "Backups". You need
the backup key (passphrase) and the data key VH_DATA_KEY of the installation; neither is in this repository.
"""
_SCP = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[^/].*$")


class RepoError(Exception):
    """The repository refused or could not be reached. `code` is an i18n message, `detail` the technical reason."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


@dataclass
class Target:
    url: str
    branch: str
    auth: str  # "ssh" | "https" | "local" (tests and development)
    user: str = ""
    token: str = ""
    ssh_private: str = ""


def has_password(url: str) -> bool:
    try:
        return url.startswith(("ssh://", "https://")) and urlsplit(url).password is not None
    except ValueError:
        return True


def url_kind(url: str, allow_local: bool) -> str | None:
    """"ssh", "https" or "local" for an acceptable repository address, else None. Addresses with a password in them
    are refused: the token belongs in its own, encrypted field."""
    if has_password(url):
        return None
    if url.startswith("ssh://") or _SCP.match(url):
        return "ssh"
    if url.startswith("https://"):
        return "https"
    if allow_local and (url.startswith("file://") or url.startswith("/")):
        return "local"
    return None


def host_of(url: str) -> str:
    if _SCP.match(url):
        return url.split("@", 1)[1].split(":", 1)[0]
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def new_ssh_key() -> tuple[str, str]:
    """(private key in OpenSSH format, public key line) of a new Ed25519 deploy key."""
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                serialization.NoEncryption()).decode()
    public = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
    return private, f"{public} vereinsheim-backup"


def clean_keys(ssh_dir: Path, older_than: float = 0) -> None:
    """Remove key files left by a run that was killed while connected."""
    if not ssh_dir.is_dir():
        return
    now = time.time()
    for f in ssh_dir.glob("key-*"):
        try:
            if now - f.stat().st_mtime >= older_than:
                f.unlink()
        except OSError:
            pass


def host_fingerprints(ssh_dir: Path, host: str) -> list[str]:
    """SHA256 fingerprints (as `ssh-keygen -l` shows them) of the host keys remembered for `host`."""
    out: list[str] = []
    try:
        lines = (ssh_dir / "known_hosts").read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split()
        names = parts[0].split(",") if parts else []
        if len(parts) >= 3 and (host in names or f"[{host}]" in " ".join(names)):
            try:
                blob = base64.b64decode(parts[2])
            except ValueError:
                continue
            digest = base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
            out.append(f"{parts[1]} SHA256:{digest}")
    return out


class _Connection:
    """A dulwich client for the target; for SSH the key lives in a file of its own only while connected."""

    def __init__(self, target: Target, ssh_dir: Path):
        self.target = target
        self.ssh_dir = ssh_dir
        self.key_file: Path | None = None

    def __enter__(self) -> tuple[GitClient, bytes]:
        if demoguard.active():
            raise RepoError("demo_blocked")  # the public demo pushes nowhere
        t = self.target
        if t.auth == "ssh":
            self.ssh_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.key_file = self.ssh_dir / f"key-{secrets.token_hex(6)}"
            fd = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(t.ssh_private)
            known = self.ssh_dir / "known_hosts"
            # keep-alives end a connection that hangs (two minutes without an answer)
            command = ("ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new "
                       f"-o UserKnownHostsFile={known} -o ConnectTimeout=20 -o ServerAliveInterval=15 "
                       "-o ServerAliveCountMax=8")
            client, path = get_transport_and_path(t.url, key_filename=str(self.key_file), ssh_command=command)
        elif t.auth == "https":
            pool = default_urllib3_manager(None, timeout=120)
            client, path = get_transport_and_path(t.url, username=t.user or "vereinsheim", password=t.token or None,
                                                  pool_manager=pool)  # type: ignore[arg-type]
        else:
            client, path = get_transport_and_path(t.url.removeprefix("file://"))
        return client, path.encode() if isinstance(path, str) else path

    def __exit__(self, *_: object) -> None:
        if self.key_file is not None:
            self.key_file.unlink(missing_ok=True)


def _ref(branch: str) -> Ref:
    return Ref(f"refs/heads/{branch}".encode())


def _why(exc: Exception) -> str:
    return (str(exc).strip() or type(exc).__name__)[:300]


def test(target: Target, ssh_dir: Path) -> bool:
    """Reach the repository; True when the branch exists already. Raises RepoError."""
    try:
        with _Connection(target, ssh_dir) as (client, path):
            refs = client.get_refs(path).refs
    except RepoError:
        raise
    except Exception as exc:  # dulwich raises many kinds (protocol, HTTP, ssh exit)
        raise RepoError("repo_failed", _why(exc)) from exc
    return _ref(target.branch) in refs


def _read_range(path: Path, start: int, size: int) -> Iterator[bytes]:
    with path.open("rb") as f:
        f.seek(start)
        left = size
        while left > 0 and (block := f.read(min(left, 1024 * 1024))):
            left -= len(block)
            yield block


def _blob_id(path: Path, start: int, size: int) -> str:
    sha = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
    for chunk in _read_range(path, start, size):
        sha.update(chunk)
    return sha.hexdigest()


@dataclass
class _Entry:
    name: str  # path below backups/
    file: Path
    start: int
    size: int
    blob_id: str = ""


@dataclass
class State:
    """What the last push left (kept in the data folder, beside the backup state)."""

    commit: str = ""
    files: int = 0
    blobs: list[str] = field(default_factory=list)
    ids: dict[str, Any] = field(default_factory=dict)  # name -> [size, mtime_ns, [blob ids]]

    @classmethod
    def load(cls, path: Path) -> "State":
        try:
            data = json.loads(path.read_text())
            return cls(commit=str(data.get("commit", "")), files=int(data.get("files", 0)),
                       blobs=[str(b) for b in data.get("blobs", [])], ids=dict(data.get("ids", {})))
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.__dict__))
        tmp.replace(path)


def _entries(files: list[Path], cache: dict[str, Any]) -> tuple[list[_Entry], dict[str, Any]]:
    """The parts of every file with their blob ids; ids are reused while name, size and time are unchanged."""
    out: list[_Entry] = []
    ids: dict[str, Any] = {}
    for file in sorted(files):
        st = file.stat()
        parts = [(0, st.st_size)] if st.st_size <= PART else [
            (start, min(PART, st.st_size - start)) for start in range(0, st.st_size, PART)]
        known = cache.get(file.name)
        if (isinstance(known, list) and len(known) == 3 and known[0] == st.st_size and known[1] == st.st_mtime_ns
                and len(known[2]) == len(parts)):
            blob_ids = [str(b) for b in known[2]]
        else:
            blob_ids = [_blob_id(file, start, size) for start, size in parts]
        ids[file.name] = [st.st_size, st.st_mtime_ns, blob_ids]
        for i, ((start, size), blob) in enumerate(zip(parts, blob_ids, strict=True)):
            name = file.name if len(parts) == 1 else f"{file.name}.part{i:03d}"
            out.append(_Entry(name, file, start, size, blob))
    return out, ids


def _commit(entries: list[_Entry]) -> tuple[list[ShaFile], Commit]:
    readme = Blob.from_string(README.encode())
    sub = Tree()
    for e in entries:
        sub.add(e.name.encode(), 0o100644, ObjectID(e.blob_id.encode()))
    root = Tree()
    root.add(b"README.md", 0o100644, readme.id)
    root.add(b"backups", 0o040000, sub.id)
    commit = Commit()
    commit.tree = root.id
    commit.author = commit.committer = b"Vereinsheim <backup@vereinsheim.invalid>"
    commit.author_time = commit.commit_time = int(time.time())
    commit.author_timezone = commit.commit_timezone = 0
    commit.message = f"Backups as of {time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC\n".encode()
    return [readme, sub, root, commit], commit


def _steps(entries: list[_Entry], remote_has: set[str]) -> list[list[_Entry]]:
    """Growing prefixes of `entries` with at most about STEP bytes the remote lacks each; the last is all."""
    steps: list[list[_Entry]] = []
    have = set(remote_has)
    budget = 0
    for i, e in enumerate(entries):
        if e.blob_id not in have:
            budget += e.size
            have.add(e.blob_id)
        if budget >= STEP and i + 1 < len(entries):
            steps.append(entries[: i + 1])
            budget = 0
    steps.append(entries)
    return steps


def push(target: Target, files: list[Path], state_file: Path, ssh_dir: Path, *, force: bool = False,
         progress: Callable[[int, int], None] | None = None) -> str:
    """Make the branch hold exactly `files` (see the module text); returns the new commit id. Raises RepoError with
    code repo_foreign_head or repo_shrinks when `force` is needed, repo_failed otherwise."""
    state = State.load(state_file)
    if not force and state.files >= 4 and len(files) < state.files * SHRINK:
        raise RepoError("repo_shrinks", f"{len(files)} < {state.files}")
    entries, ids = _entries(files, state.ids)
    total = sum(e.size for e in entries)
    deadline = time.monotonic() + DEADLINE
    ref = _ref(target.branch)
    sent = 0
    commit_id = ""
    for step in _steps(entries, set(state.blobs)):
        objects, commit = _commit(step)
        seen: dict[str, ObjectID | None] = {}
        last = state

        def update_refs(refs: dict[Ref, ObjectID], commit: Commit = commit, seen: dict[str, ObjectID | None] = seen,
                        last: State = last, force: bool = force) -> dict[Ref, ObjectID]:
            head = refs.get(ref)
            seen["head"] = head
            if head is not None and not force and head.decode() != last.commit:
                raise RepoError("repo_foreign_head", head.decode()[:12])
            return {**refs, ref: commit.id}

        def generate_pack_data(*_: object, objects: list[ShaFile] = objects, step: list[_Entry] = step,
                               seen: dict[str, ObjectID | None] = seen, last: State = last,
                               **__: object) -> tuple[int, Iterator[UnpackedObject]]:
            head = seen.get("head")
            known = set(last.blobs) if head is not None and head.decode() == last.commit else set()
            todo: dict[str, _Entry] = {}
            for e in step:
                if e.blob_id not in known:
                    todo.setdefault(e.blob_id, e)

            def stream() -> Iterator[UnpackedObject]:
                nonlocal sent
                for obj in objects:
                    yield full_unpacked_object(obj)
                for e in todo.values():
                    if time.monotonic() > deadline:
                        raise RepoError("repo_failed", "took longer than allowed")
                    yield full_unpacked_object(Blob.from_string(b"".join(_read_range(e.file, e.start, e.size))))
                    sent = min(total, sent + e.size)
                    if progress:
                        progress(sent, total)

            return len(objects) + len(todo), stream()

        try:
            with _Connection(target, ssh_dir) as (client, path):
                result = client.send_pack(path, update_refs, generate_pack_data)
        except RepoError:
            raise
        except Exception as exc:
            if isinstance(exc.__context__, RepoError):
                raise exc.__context__ from None
            raise RepoError("repo_failed", _why(exc)) from exc
        problems = {k: v for k, v in (result.ref_status or {}).items() if v}
        if problems:
            raise RepoError("repo_failed", "; ".join(f"{k.decode(errors='replace')}: {v}" for k, v in problems.items()))
        commit_id = commit.id.decode()
        state = State(commit=commit_id, files=len({e.file.name for e in step}), blobs=sorted({e.blob_id for e in step}),
                      ids=ids)
        state.save(state_file)
        force = True  # the later steps move our own commit on
    return commit_id
