"""Whether a server keeps the club's files encrypted (Kristian, 2026-12-22: „verschlüssung auch auf Server optional“).

On unless the club switches it off (stored setting "files", `filestore.encrypts`). Off, whoever can read the server's
disk can read applications, receipts and pictures without a key. Bank details and passwords in the database stay
encrypted, and so do the store's temporary files. After a change the background run turns every file over.
"""

import errno
import logging
import time
from collections import deque

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from . import backup, crypto, db, filestore, worker
from . import settings as club_settings
from .commands import CommandError, Context, command
from .config import settings
from .models import StoredFile
from .schemas import Empty, In, Out

log = logging.getLogger("vereinsheim")


TURN = 1.0  # seconds of turning files over at a stretch, then others may have the folder
REST = 0.3
TRIES = 10  # stretches cut short because another writer held the database


@worker.housekeeping
def follow_setting() -> None:
    """Encrypt the files that lie open, or the other way round: after the setting changed, after a restore, and those
    stored before every file was encrypted. One short transaction per file, which asks the setting again. Never beside
    a backup or an export: they would miss a file that moves between their look at the database and at the folder.
    So the folder is taken for a second at a time; if a backup gets it, the end of the backup starts this again."""
    todo: deque[int] | None = None
    tries = 0
    try:
        while True:
            with backup._folder_lock(patience=1.0):  # the hourly clean-up has it only for a moment
                with db.session() as s:
                    filestore.store().tidy(s)  # what an earlier run, stopped half-way, left
                    if todo is None:
                        todo = deque(s.scalars(select(StoredFile.id).where(
                            filestore.other_way(filestore.encrypts(s))).order_by(StoredFile.id)))
                if not todo:
                    return
                end = time.monotonic() + TURN
                try:
                    while todo and time.monotonic() < end:
                        _turn(todo[0])
                        todo.popleft()
                except OperationalError as exc:  # another writer has the database for long: the same file again
                    tries += 1
                    if "locked" not in str(exc).lower() or tries >= TRIES:
                        raise
                with db.session() as s:
                    filestore.store().tidy(s)
            if not todo or worker.pause(REST):
                return
    except CommandError:  # a backup runs
        log.info("%d files are turned over once the backup is done", len(todo or ()))
    except OSError as exc:
        log.warning("%d files stay as they are for now: %s", len(todo or ()), exc.strerror or type(exc).__name__)


def _turn(file_id: int) -> None:
    try:
        with db.session(write=True) as s:
            row = s.scalar(select(StoredFile).where(StoredFile.id == file_id,
                                                    filestore.other_way(filestore.encrypts(s))))
            if row is not None:
                filestore.store_of(row).turn(s, row)
    except (OSError, ValueError, crypto.InvalidToken) as exc:  # missing or damaged: the others all the same
        if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT, errno.EROFS):
            raise  # it would be the same with every other file
        log.warning("file %s stays as it is for now: %s", file_id, type(exc).__name__)


class FilesOut(Out):
    encrypted: bool
    waiting: int  # files that still lie the other way


def _out(s: Session) -> FilesOut:
    return FilesOut(encrypted=filestore.encrypts(s), waiting=filestore.waiting(s))


@command("backup_files", "Whether the server keeps the club's files encrypted, and how many are still to be turned "
         "over.", input=Empty, output=FilesOut, method="GET", path="/backup/file-encryption", tag=backup.TAG)
def backup_files(ctx: Context, _: Empty) -> FilesOut:
    return _out(ctx.session)


class FilesIn(In):
    encrypted: bool


@command("backup_files_update", "Whether the server keeps the club's files (applications, receipts, minutes, pictures) "
         "encrypted with the data key. The files that are there are turned over in the background. Bank details and "
         "passwords in the database are encrypted in any case. Not in the desktop app.",
         input=FilesIn, output=FilesOut, method="PUT", path="/backup/file-encryption", tag=backup.TAG)
def backup_files_update(ctx: Context, p: FilesIn) -> FilesOut:
    if settings().local:
        raise CommandError("files_desktop", 409)
    club_settings.store(ctx.session, "files", club_settings.FileSettings(encrypted=p.encrypted))
    ctx.session.flush()
    worker.housekeep_after_commit(ctx.session)
    return _out(ctx.session)
