"""Whether a server keeps the club's files encrypted (Kristian, 2026-12-22: „verschlüssung auch auf Server optional“).

On unless the club switches it off (stored setting "files", `filestore.encrypts`). Off, whoever can read the server's
disk can read applications, receipts and pictures without a key. In any case encrypted: bank details and passwords in
the database, prepared downloads, and the backups themselves. After a change the background run turns every file over.
"""

import logging

from sqlalchemy import ColumnElement, and_, func, not_, select
from sqlalchemy.orm import Session

from . import backup, crypto, db, filestore, worker
from . import settings as club_settings
from .commands import CommandError, Context, command
from .config import settings
from .models import StoredFile
from .schemas import Empty, In, Out

log = logging.getLogger("vereinsheim")


def _other_way(encrypted: bool) -> ColumnElement[bool]:
    """The files that lie the other way than the club wants."""
    return and_(StoredFile.encrypted.is_not(encrypted), not_(StoredFile.location.startswith(filestore.TEMPORARY)))


@worker.housekeeping
def follow_setting() -> None:
    """Encrypt the files that lie open, or the other way round: after the setting changed, after a restore, and those
    stored before every file was encrypted. One short transaction per file, which asks the setting again. Never beside
    a backup or an export: they would miss a file that moves between their look at the database and at the folder."""
    with db.session() as s:
        waiting = list(s.scalars(select(StoredFile.id).where(_other_way(filestore.encrypts(s)))))
    if not waiting:
        return
    try:
        with backup._folder_lock():
            for file_id in waiting:
                _turn(file_id)
    except CommandError:  # a backup runs: at the next look
        log.info("%d files are turned over later, a backup is running", len(waiting))


def _turn(file_id: int) -> None:
    try:
        with db.session(write=True) as s:
            row = s.scalar(select(StoredFile).where(StoredFile.id == file_id, _other_way(filestore.encrypts(s))))
            if row is not None:
                filestore.store_of(row).turn(s, row)
    except (OSError, ValueError, crypto.InvalidToken) as exc:  # missing, or not to be read or written now
        log.warning("file %s stays as it is for now: %s", file_id, type(exc).__name__)


class FilesOut(Out):
    encrypted: bool
    waiting: int  # files that still lie the other way


def _out(s: Session) -> FilesOut:
    encrypted = filestore.encrypts(s)
    waiting = s.scalar(select(func.count()).select_from(StoredFile).where(_other_way(encrypted)))
    return FilesOut(encrypted=encrypted, waiting=waiting or 0)


@command("backup_files", "Whether the server keeps the club's files encrypted, and how many are still to be turned "
         "over.", input=Empty, output=FilesOut, method="GET", path="/backup/file-encryption", tag=backup.TAG)
def backup_files(ctx: Context, _: Empty) -> FilesOut:
    return _out(ctx.session)


class FilesIn(In):
    encrypted: bool


@command("backup_files_update", "Whether the server keeps the club's files (applications, receipts, minutes, pictures) "
         "encrypted with the data key. The files that are there are turned over in the background. Bank details and "
         "passwords in the database, prepared downloads and backups are encrypted in any case. Not in the desktop app.",
         input=FilesIn, output=FilesOut, method="PUT", path="/backup/file-encryption", tag=backup.TAG)
def backup_files_update(ctx: Context, p: FilesIn) -> FilesOut:
    if settings().local:
        raise CommandError("files_desktop", 409)
    club_settings.store(ctx.session, "files", club_settings.FileSettings(encrypted=p.encrypted))
    ctx.session.flush()
    worker.housekeep_after_commit(ctx.session)
    return _out(ctx.session)
