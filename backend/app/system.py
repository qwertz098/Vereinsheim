"""Facts about the running installation, for the administration and for scripts."""

from . import __version__, migrations
from .commands import Context, command
from .config import settings
from .db import engine
from .schemas import Empty, Out


class SystemInfo(Out):
    version: str
    schema_version: int
    file_store: str  # "folder": receipts and generated files in the data volume
    admin_nets: list[str]
    last_good_backup: str | None  # when the last backup that passed its test was made (backup.py)
    backup_overdue: bool  # none, or older than two days: the app shows every administrator a warning


@command("system_info", "Version, database schema version, where files are kept and whether backups are overdue.",
         input=Empty, output=SystemInfo, method="GET", path="/system", tag="system")
def system_info(ctx: Context, _: Empty) -> SystemInfo:
    from . import backup

    last, overdue = backup.health()
    return SystemInfo(version=__version__, schema_version=migrations.current_version(engine()), file_store="folder",
                      admin_nets=[str(n) for n in settings().admin_nets], last_good_backup=last,
                      backup_overdue=overdue and not settings().demo)  # the demo makes no nightly backups
