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


@command("system_info", "Version, database schema version and where files are kept.", input=Empty,
         output=SystemInfo, method="GET", path="/system", tag="system")
def system_info(ctx: Context, _: Empty) -> SystemInfo:
    return SystemInfo(version=__version__, schema_version=migrations.current_version(engine()), file_store="folder",
                      admin_nets=[str(n) for n in settings().admin_nets])
